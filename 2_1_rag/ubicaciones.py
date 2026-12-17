"""Sitúa cada parte en el mapa a partir de su punto kilométrico.

Los partes no traen coordenadas. `localizacion` es un código de PK: «10NL40» es el kilómetro
10,40 de la calzada NL. Se proyecta sobre el trazado de la vía (mapa/ejes.json). El distrito del
parte no se usa: no guarda relación con el PK (el km 8 de la M-30 aparece en todos los distritos).
"""

import json
import re
from bisect import bisect_left
from functools import lru_cache
from pathlib import Path

import pandas as pd

from numeros import formato

CODIGO = re.compile(r"^(\d{2})([A-Z]{2})(\d{2})$")
HOLGURA = 0.6  # km que un PK puede salirse de los extremos del trazado
PK_MAX_M30 = 33
NOMBRES = {
    "M30": "M-30", "A1": "A-1", "A2": "A-2", "A3": "A-3", "A4": "A-4", "A42": "A-42", "A5": "A-5",
    "M11": "M-11", "M23": "M-23", "M500": "M-500", "M607": "M-607",
    "AV.ANDALUCIA": "Avenida de Andalucía",
}  # fmt: skip


@lru_cache(maxsize=1)
def _ejes() -> dict[str, list[list[float]]]:
    ruta = Path(__file__).resolve().parent / "mapa" / "ejes.json"
    return json.loads(ruta.read_text(encoding="utf-8"))


def _punto(eje: str, pk: float) -> tuple[float, float] | None:
    """Longitud y latitud de un PK; None si queda fuera de la vía."""
    tabla = _ejes().get(eje)
    if not tabla or not tabla[0][0] - HOLGURA <= pk <= tabla[-1][0] + HOLGURA:
        return None
    pk = min(max(pk, tabla[0][0]), tabla[-1][0])
    i = max(1, bisect_left(tabla, pk, key=lambda fila: fila[0]))
    (pk0, lon0, lat0), (pk1, lon1, lat1) = tabla[i - 1], tabla[i]
    t = (pk - pk0) / (pk1 - pk0) if pk1 > pk0 else 0.0
    return round(lon0 + t * (lon1 - lon0), 5), round(lat0 + t * (lat1 - lat0), 5)


def situar(localizacion: str, carretera: str | None) -> dict | None:
    """Posición de un código de PK, con una descripción y si es aproximada."""
    partes = CODIGO.match(localizacion or "")
    if not partes:
        return None
    km, calzada, resto = int(partes[1]), partes[2], int(partes[3])
    via = carretera if isinstance(carretera, str) else "M30"
    if not calzada.startswith("R"):
        pk = km + resto / 100
        if (via != "M30" or pk < PK_MAX_M30) and (punto := _punto(via, pk)):
            lugar = f"{NOMBRES[via]}, km {formato(pk)}"
            return {"lon": punto[0], "lat": punto[1], "lugar": lugar, "aproximado": False}
    # Los ramales se numeran por el km de la M-30 del que salen; los otros dos dígitos miden
    # dentro del ramal. Lo mismo hacen los accesos de otras vías.
    if km < PK_MAX_M30 and (punto := _punto("M30", min(km + 0.5, 32))):
        otra = "" if via == "M30" else f" con {NOMBRES.get(via, via)}"
        clase = "ramal" if calzada.startswith("R") else "acceso"
        lugar = f"M-30, {clase} del km {km}{otra}"
        return {"lon": punto[0], "lat": punto[1], "lugar": lugar, "aproximado": True}
    return None  # Los códigos 98 y 99 no son kilómetros de ninguna vía.


def _foto(row: dict) -> str:
    """Foto de la M-30 en condiciones parecidas a las del parte."""
    if row["ubicacion"] == "TÚNEL":
        return "tunel"
    if row["hora_decimal"] < 7 or row["hora_decimal"] >= 21:
        return "noche"
    if row["estado_firme"] in ("Mojado", "Húmedo"):
        return "lluvia"
    if row["circulacion"] in ("CONGESTIONADA", "DENSA"):
        return "trafico"
    return "dia"


def ficha(row: dict) -> dict | None:
    """Lo que enseña la tarjeta de un parte en el mapa; None si no se puede situar."""
    sitio = situar(row["localizacion"], row["carretera"])
    if sitio is None:
        return None

    def valor(campo: str):
        dato = row[campo]
        if pd.isna(dato):
            return None
        return int(dato) if isinstance(dato, float) else dato

    campos = (
        "fecha", "hora", "carretera", "tipo_via", "ubicacion", "tipo_accidente", "tipo_colision",
        "estado_firme", "circulacion", "vehiculos_implicados", "motos_implicadas",
        "pesados_implicados", "heridos_leves", "heridos_graves", "victimas_mortales", "descripcion",
    )  # fmt: skip
    return {
        "numero": row["numero_incidencia"],
        **sitio,
        **{campo: valor(campo) for campo in campos},
        "carretera": NOMBRES.get(row["carretera"], row["carretera"])
        if isinstance(row["carretera"], str)
        else None,
        "grave": bool(row["grave"]),
        "foto": _foto(row),
    }
