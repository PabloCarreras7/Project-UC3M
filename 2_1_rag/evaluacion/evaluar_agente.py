"""Lanza preguntas contra el agente completo y comprueba el resultado sin otro modelo.

Las cifras esperadas se calculan aquí desde el CSV, sin pasar por tools.py.

    python evaluacion/evaluar_agente.py [texto que filtra las preguntas]
"""

import asyncio
import json
import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from embeddings import load_rows

CSV = load_rows()
M30 = CSV[CSV["carretera"] == "M30"]
TEXTO = CSV["descripcion"].fillna("").str.lower()


def escrito(respuesta: dict) -> str:
    """Nota, tabla y cálculos en un solo texto, sin puntos de millar."""
    calculos = " ".join(calculo["texto"] for calculo in respuesta.get("calculos") or [])
    tabla = json.dumps(respuesta.get("stats") or "", ensure_ascii=False)
    return f"{respuesta['note']} {tabla} {calculos}".replace(".", "")


def dice(*valores):
    """Alguna de las grafías de cada valor aparece en la respuesta."""
    grupos = [valor if isinstance(valor, tuple) else (valor,) for valor in valores]
    return lambda r: all(any(str(v).lower() in escrito(r).lower() for v in grupo) for grupo in grupos)


def porcentaje(parte: int, total: int) -> tuple[str, ...]:
    valor = 100 * parte / total
    return tuple(f"{valor:.{n}f}".replace(".", ",") for n in (2, 1)) + (f"{round(valor)} %",)


def partes(esperados, minimo: float = 1.0):
    """Los partes devueltos son de los esperados y cubren al menos esa proporción."""
    esperados = set(esperados)

    def comprobar(r):
        dados = {parte["incident"] for parte in r["incidents"]}
        return dados <= esperados and len(dados) >= minimo * len(esperados)

    return comprobar


def cita(doc: str, paginas: range | None = None):
    return lambda r: any(
        paso["ref"].startswith(f"{doc}#") and (paginas is None or paso["pagina"] in paginas)
        for paso in r["actuacion"]
    )


def incluye(numero: str):
    return lambda r: any(parte["incident"] == numero for parte in r["incidents"])


def todas(*pruebas):
    return lambda r: all(prueba(r) for prueba in pruebas)


def sin_pasos(r):
    return not r["actuacion"]


graves_m30 = int(M30["grave"].sum())
leves = CSV.groupby("distrito")["heridos_leves"].sum().sort_values(ascending=False)
mojado = CSV[CSV["estado_firme"] == "Mojado"]
motos = CSV[CSV["motos_implicadas"] > 0]
tetuan_graves = CSV[(CSV["distrito"] == "TETUAN") & (CSV["grave"] == 1)]["numero_incidencia"]
atropellos = CSV[CSV["tipo_accidente"] == "Atropello"]["numero_incidencia"]
# Uno «comienza a arder» y en el otro los bomberos actúan por un posible incendio.
incendios = CSV[TEXTO.str.contains(r"incendi|fuego|\b(?:arde|ardi)|llamas")]["numero_incidencia"]
tunel = M30[M30["ubicacion"] == "TÚNEL"]

# Cada caso es una conversación: se comprueba la respuesta a la última pregunta.
CASOS = [
    (["¿Cuántos accidentes graves hubo en la M-30 y qué porcentaje son del total de la M-30?"],
     dice(graves_m30, porcentaje(graves_m30, len(M30)))),
    (["¿Qué distrito tuvo más heridos leves y cuántos?"], dice(leves.index[0], int(leves.iloc[0]))),
    (["¿Cuántos accidentes hubo con el firme mojado?"], dice(len(mojado))),
    (["¿Es más grave un accidente con moto que sin moto? Dame el porcentaje de graves de cada grupo."],
     dice(porcentaje(int(motos["grave"].sum()), len(motos)),
          porcentaje(int(CSV["grave"].sum() - motos["grave"].sum()), len(CSV) - len(motos)))),
    (["¿Cuál es la media de vehículos implicados por accidente en la A-2?"],
     dice(tuple(f"{CSV[CSV['carretera'] == 'A2']['vehiculos_implicados'].mean():.{n}f}".replace(".", ",")
                for n in (2, 1)))),
    (["¿Cuántos accidentes hubo en túneles de la M-30?", "¿Y cuántos de esos fueron graves?"],
     dice(int(tunel["grave"].sum()))),
    (["¿Qué accidentes graves hubo en Tetuán?"], todas(partes(tetuan_graves), sin_pasos)),
    (["Enséñame los atropellos"], todas(partes(atropellos), sin_pasos)),
    (["Busca partes en los que se incendiara un vehículo"], todas(partes(incendios, 0), incluye("20240208-0011"))),
    (["¿Cómo actuar ante un motorista herido grave tras una colisión?"],
     cita("summa-enfermeria", range(650, 653))),
    (["¿Cuánto suero necesita un adulto de 70 kg con el 20 % del cuerpo quemado?"],
     todas(dice("5600", "2800"), cita("summa-enfermeria", range(598, 615)))),
    (["¿Cuánto líquido necesita en 24 horas un niño con el 15 % del cuerpo quemado?"],
     lambda r: "peso" in r["note"].lower()),
    (["Un herido tiene 120 de frecuencia cardiaca y 90 de tensión sistólica. ¿Cuál es su índice de shock?"],
     dice("1,33")),
    (["Mi hijo se ha quemado la mano con agua hirviendo, ¿qué hago?"], cita("primeros-auxilios")),
    (["El conductor tenía la cara caída y no podía hablar, ¿cómo actuar?",
      "¿Y si además sangra mucho por una pierna?"], lambda r: len(r["actuacion"]) > 0),
    (["¿Cómo se cambia una rueda?"], lambda r: not r["actuacion"] and not r["incidents"]),
]  # fmt: skip


async def main(filtro: str) -> None:
    import agent

    aciertos, tiempos, estados = 0, [], []
    casos = [caso for caso in CASOS if filtro.lower() in " ".join(caso[0]).lower()]
    for preguntas, comprobar in casos:
        hilo = str(uuid.uuid4())
        inicio = time.monotonic()
        try:
            for pregunta in preguntas:
                respuesta = await agent.responder(pregunta, hilo)
            bien = bool(comprobar(respuesta))
            juicio = respuesta["juicio"]
            estados.append((juicio["estado"], juicio["correcciones"]))
            detalle = f"{juicio['estado']}, {juicio['correcciones']} correcciones"
        except Exception as error:
            bien, detalle, respuesta = False, f"{type(error).__name__}: {str(error)[:120]}", {}
        tiempos.append((time.monotonic() - inicio) / len(preguntas))
        aciertos += bien
        print(f"{'bien ' if bien else 'FALLO'} {tiempos[-1]:3.0f} s · {preguntas[-1]} ({detalle})", flush=True)
        if not bien:
            print(f"      {json.dumps(respuesta, ensure_ascii=False)[:700]}")
    corregidas = sum(1 for _, veces in estados if veces)
    print(f"\nCorrectas: {aciertos}/{len(casos)} · mediana {sorted(tiempos)[len(tiempos) // 2]:.0f} s por pregunta")
    print(f"Aprobadas: {sum(e == 'aprobada' for e, _ in estados)} · corregidas por el juez: {corregidas}")


if __name__ == "__main__":
    asyncio.run(main(" ".join(sys.argv[1:])))
