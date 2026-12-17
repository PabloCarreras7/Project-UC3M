"""Construye los artefactos que acompañan a la respuesta: gráfico, mapa y fragmentos citados.

Se construyen después de la revisión del juez y sin ningún modelo. El agente solo indica cómo
dibujar el gráfico y qué partes lleva el mapa; las cifras salen de la tabla ya revisada, los
puntos, del CSV, y los fragmentos, de los PDF.
"""

from functools import lru_cache

from pydantic import ValidationError

from numeros import leer_cifra
from respuesta import Evidencia
from tools import DATA, Filtros, _applied, _resolve, _select
from ubicaciones import ficha
from visor import localizar

TIPOS = ("barras", "lineas", "sectores")
MAX_SECTORES = 6
MAX_SERIES = 4


@lru_cache(maxsize=1)
def fichas() -> dict[str, dict]:
    """Todos los partes que se pueden situar, por número."""
    filas = (ficha(row) for row in DATA.to_dict("records"))
    return {fila["numero"]: fila for fila in filas if fila}


def grafico(respuesta: dict) -> dict | None:
    """Series numéricas de la tabla. Sin dos grupos que comparar no hay gráfico."""
    tabla, pedido = respuesta["stats"], respuesta.get("grafico") or {}
    if not tabla or len(tabla["rows"]) < 2:
        return None
    # Una fila de total aplastaría a las demás y en un reparto contaría doble.
    filas = [fila for fila in tabla["rows"] if not fila[0].strip().lower().startswith("total")]
    if len(filas) < 2:
        return None
    columnas = {}
    for i, nombre in enumerate(tabla["columns"][1:], start=1):
        cifras = [leer_cifra(fila[i]) for fila in filas]
        if all(cifras) and len({unidad for _, unidad in cifras}) == 1:
            columnas[nombre] = ([valor for valor, _ in cifras], cifras[0][1])
    pedidas = [nombre for nombre in pedido.get("columnas") or [] if nombre in columnas]
    elegidas = pedidas or list(columnas)[:1]
    if not elegidas:
        return None
    # Un solo eje: las series con otra unidad que la primera se quedan en la tabla.
    unidad = columnas[elegidas[0]][1]
    elegidas = [nombre for nombre in elegidas if columnas[nombre][1] == unidad][:MAX_SERIES]
    tipo = pedido.get("tipo") if pedido.get("tipo") in TIPOS else "barras"
    if tipo == "sectores" and (len(elegidas) > 1 or len(filas) > MAX_SECTORES):
        tipo = "barras"
    return {
        "id": "grafico",
        "clase": "grafico",
        "titulo": str(pedido.get("titulo") or "Datos de la consulta"),
        "tipo": tipo,
        "unidad": unidad,
        "eje": tabla["columns"][0],
        "series": elegidas,
        "filas": [
            {"grupo": fila[0], "valores": [columnas[nombre][0][i] for nombre in elegidas]}
            for i, fila in enumerate(filas)
        ],
    }


def mapa(respuesta: dict) -> dict | None:
    """Partes de la respuesta o, si el agente lo pide, todos los que cumplen unos filtros."""
    pedido = respuesta.get("mapa")
    numeros = [parte["incident"] for parte in respuesta["incidents"]]
    criterio = "Partes de la respuesta"
    if pedido is not None:
        try:
            filtros = Filtros.model_validate(pedido.get("filtros") or {})
        except ValidationError:
            filtros = None
        textos = pedido.get("texto_contiene")
        textos = [str(texto) for texto in textos] if isinstance(textos, list) else None
        resuelto, error = _resolve(filtros)
        if filtros is not None and not error:
            numeros = _select(resuelto, textos)["numero_incidencia"].tolist()
            criterio = f"Filtros: {_applied(resuelto, textos)}"
    situados = [numero for numero in numeros if numero in fichas()]
    if not situados:
        return None
    return {
        "id": "mapa",
        "clase": "mapa",
        "titulo": str((pedido or {}).get("titulo") or "Mapa de los accidentes"),
        "criterio": criterio,
        "partes": situados,
        "sin_situar": len(numeros) - len(situados),
    }


def fragmentos(respuesta: dict, evidencia: Evidencia) -> dict[str, list[dict]]:
    """Pasos y cálculos, cada uno con el lugar del PDF en el que se apoya."""

    def visor(ref: str, texto: str, cita: str = "") -> dict | None:
        return localizar(ref, evidencia.pasajes.get(ref, ""), texto, cita)

    return {
        "actuacion": [
            {**paso, "visor": visor(paso["ref"], paso["paso"], paso["cita"])}
            for paso in respuesta["actuacion"]
        ],
        "calculos": [
            {
                **calculo,
                "cita": calculo["cita"]
                and {
                    **calculo["cita"],
                    "visor": visor(calculo["ref"], f"{calculo['concepto']} {calculo['expresion']}"),
                },
            }
            for calculo in respuesta["calculos"]
        ],
    }
