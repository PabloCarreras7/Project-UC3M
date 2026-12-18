"""Genera ejes.json: el trazado de cada vía con su punto kilométrico (PK).

Los partes sitúan el accidente con un código de PK («10NL40»: kilómetro 10,40, calzada NL), sin
coordenadas. El trazado sale de OpenStreetMap (ODbL). El PK se ajusta con los hitos kilométricos
que hay en OpenStreetMap y, donde no hay, con las salidas, que se numeran por kilómetro.

    python mapa/generar_ejes.py [respuesta_overpass.json]
"""

import heapq
import json
import math
import statistics
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from pathlib import Path

DESTINO = Path(__file__).resolve().parent / "ejes.json"
OVERPASS = "https://overpass-api.de/api/interpreter"
ZONA = "40.34,-3.83,40.54,-3.60"
CONSULTA = f"""[out:json][timeout:120];
way["highway"~"^(motorway|trunk)$"]["ref"]({ZONA});
out body geom;
node["highway"~"^(motorway_junction|milestone)$"]({ZONA});
out body;"""

# Puntos de paso (lat, lon) en el sentido en que crece el PK. La M-30 da la vuelta completa.
PASO = {
    "M-30": [
        (40.4812, -3.6737), (40.4470, -3.6622), (40.4200, -3.6592), (40.3941, -3.6740),
        (40.3834, -3.6868), (40.3933, -3.7016), (40.3995, -3.7190), (40.4080, -3.7214),
        (40.4210, -3.7233), (40.4338, -3.7380), (40.4503, -3.7418), (40.4666, -3.7493),
        (40.4726, -3.7312), (40.4811, -3.7090), (40.4845, -3.6978), (40.4838, -3.6774),
    ],
    "A-1": [(40.4845, -3.6735), (40.5133, -3.6564)],
    "A-2": [(40.4403, -3.6696), (40.4498, -3.6174)],
    "A-3": [(40.4063, -3.6660), (40.3892, -3.6140)],
    "A-4": [(40.3810, -3.6850), (40.3613, -3.6789)],
    "A-5": [(40.4107, -3.7393), (40.3597, -3.8159)],
    "A-42": [(40.3956, -3.7041), (40.3645, -3.7207)],
    "M-607": [(40.4845, -3.6940), (40.5253, -3.6892)],
    "M-11": [(40.4842, -3.6717), (40.4750, -3.6303)],
}  # fmt: skip
# Arranque urbano, que en OpenStreetMap ya no lleva el nombre de la carretera: se une en recta.
ARRANQUE = {
    "A-4": [(40.3885, -3.6925), (40.3825, -3.6880)],
    "A-5": [(40.4135, -3.7240), (40.4125, -3.7330)],
}
# La M-11 nace en la M-30; sus salidas no sirven para ajustarla porque se mezclan con las de la M-40.
INICIO = {"M-11": 0.1}
# Hitos y extremos conocidos de la M-30: PK, lat, lon.
HITOS_M30 = [(0, 40.4845, -3.6727), (27, 40.47255, -3.73122), (29.1, 40.48106, -3.70899), (29.2, 40.48137, -3.70752)]


def metros(a, b) -> float:
    x = math.radians(b[1] - a[1]) * math.cos(math.radians(a[0]))
    return 6371000 * math.hypot(x, math.radians(b[0] - a[0]))


def grafo(vias: list[dict], ref: str):
    puntos, aristas = {}, defaultdict(list)
    for via in vias:
        if ref not in [item.strip() for item in via["tags"]["ref"].split(";")]:
            continue
        # La calzada central representa a la vía; la lateral queda como alternativa.
        peso = 3 if "lateral" in via["tags"].get("name", "").lower() else 1
        for nodo, punto in zip(via["nodes"], via["geometry"]):
            puntos[nodo] = (punto["lat"], punto["lon"])
        for a, b in zip(via["nodes"], via["nodes"][1:]):
            largo = metros(puntos[a], puntos[b]) * peso
            aristas[a].append((b, largo))
            # En las radiales basta una línea: solo la M-30 necesita respetar el sentido.
            if ref != "M-30" or via["tags"].get("oneway") != "yes":
                aristas[b].append((a, largo))
    # Salva los huecos que deja un enlace sin el nombre de la vía o un tramo en obras (A-5).
    if ref == "M-30":
        entradas = {b for salidas in aristas.values() for b, _ in salidas}
        finales = [nodo for nodo in puntos if not aristas.get(nodo)]
        inicios = [nodo for nodo in puntos if nodo not in entradas]
    else:
        finales = inicios = [nodo for nodo in puntos if len(aristas[nodo]) == 1]
    for a in finales:
        for b in inicios:
            if a != b and (hueco := metros(puntos[a], puntos[b])) < (900 if ref == "M-30" else 2500):
                aristas[a].append((b, hueco * 4 + 50))
    return puntos, aristas


def trazar(puntos, aristas, paso) -> list[tuple[float, float]]:
    """Camino más corto, en el sentido de la marcha, que pasa cerca de todos los puntos."""

    def cercanos(objetivo):
        return sorted(puntos, key=lambda nodo: metros(puntos[nodo], objetivo))[:8]

    caminos = {nodo: (2 * metros(puntos[nodo], paso[0]), [nodo]) for nodo in cercanos(paso[0])}
    for objetivo in paso[1:]:
        coste = {nodo: valor for nodo, (valor, _) in caminos.items()}
        previo, cola, hechos = {}, [(valor, nodo) for nodo, valor in coste.items()], set()
        heapq.heapify(cola)
        while cola:
            valor, nodo = heapq.heappop(cola)
            if nodo in hechos:
                continue
            hechos.add(nodo)
            for otro, largo in aristas.get(nodo, []):
                if valor + largo < coste.get(otro, math.inf):
                    coste[otro], previo[otro] = valor + largo, nodo
                    heapq.heappush(cola, (valor + largo, otro))
        nuevos = {}
        for destino in cercanos(objetivo):
            if destino not in coste:
                continue
            tramo = [destino]
            while tramo[-1] in previo:
                tramo.append(previo[tramo[-1]])
            total = coste[destino] + 2 * metros(puntos[destino], objetivo)
            nuevos[destino] = (total, caminos[tramo[-1]][1] + tramo[::-1][1:])
        caminos = nuevos
    return [puntos[nodo] for nodo in min(caminos.values())[1]]


def proyectar(linea, recorrido, punto) -> tuple[float, float]:
    """Distancia del punto a la línea y kilómetros recorridos hasta su proyección."""
    k = math.cos(math.radians(punto[0]))
    mejor = (math.inf, 0.0)
    for i, (a, b) in enumerate(zip(linea, linea[1:])):
        ax, ay = (a[1] - punto[1]) * k, a[0] - punto[0]
        dx, dy = (b[1] - a[1]) * k, b[0] - a[0]
        largo = dx * dx + dy * dy
        t = max(0.0, min(1.0, -(ax * dx + ay * dy) / largo)) if largo else 0.0
        lejos = math.radians(math.hypot(ax + t * dx, ay + t * dy)) * 6371000
        mejor = min(mejor, (lejos, recorrido[i] + t * (recorrido[i + 1] - recorrido[i])))
    return mejor


def interpolar(x: float, tabla: list[tuple[float, float]]) -> float:
    """Lineal entre los puntos de la tabla; fuera de ella prolonga el último tramo."""
    for (x0, y0), (x1, y1) in zip(tabla, tabla[1:]):
        if x <= x1 or (x1, y1) == tabla[-1]:
            return y0 + (x - x0) * (y1 - y0) / (x1 - x0)
    raise ValueError("tabla vacía")


def main() -> None:
    if len(sys.argv) > 1:
        datos = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    else:
        peticion = urllib.request.Request(
            OVERPASS,
            data=urllib.parse.urlencode({"data": CONSULTA}).encode(),
            headers={"User-Agent": "mapa-accidentes/1.0"},
        )
        datos = json.load(urllib.request.urlopen(peticion, timeout=180))
    vias = [item for item in datos["elements"] if item["type"] == "way"]
    salidas = [
        (int("".join(c for c in item["tags"]["ref"][:2] if c.isdigit())), item["lat"], item["lon"])
        for item in datos["elements"]
        if item["type"] == "node" and item["tags"].get("highway") == "motorway_junction"
        and item["tags"].get("ref", "")[:1].isdigit()
    ]  # fmt: skip

    ejes = {}
    for ref, paso in PASO.items():
        linea = trazar(*grafo(vias, ref), paso)
        linea = ARRANQUE.get(ref, []) + linea
        recorrido = [0.0]
        for a, b in zip(linea, linea[1:]):
            recorrido.append(recorrido[-1] + metros(a, b) / 1000)
        en_via = [
            (numero, km)
            for numero, lat, lon in salidas
            for lejos, km in [proyectar(linea, recorrido, (lat, lon))]
            if lejos < 30
        ]
        if ref == "M-30":
            tabla = [(proyectar(linea, recorrido, (lat, lon))[1], pk) for pk, lat, lon in HITOS_M30]
            pks = [interpolar(km, tabla[:2] + tabla[3:]) for km in recorrido]
        else:
            # Una salida N está entre el PK N y el N+1: se toma el medio y la mediana de todas.
            ajuste = statistics.median(numero + 0.5 - km for numero, km in en_via)
            ajuste = INICIO.get(ref, ajuste)
            pks = [km + ajuste for km in recorrido]
        error = [
            abs(numero + 0.5 - interpolar(km, list(zip(recorrido, pks)))) for numero, km in en_via
        ]
        print(f"{ref}: PK {pks[0]:.2f}-{pks[-1]:.2f} · {len(linea)} puntos · {len(en_via)} salidas"
              f" · desvío mediano {statistics.median(error):.2f} km")  # fmt: skip
        ejes[ref.replace("-", "")] = [
            [round(pk, 3), round(lon, 5), round(lat, 5)] for pk, (lat, lon) in zip(pks, linea)
        ]
    DESTINO.write_text(json.dumps(ejes, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
