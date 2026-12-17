"""Normaliza la respuesta del agente y comprueba lo que se puede comprobar sin un modelo.

El modelo solo escribe identificadores; el documento, la página, la fecha, el distrito y el
resultado de cada cuenta los pone el servidor. Lo que no salió de una herramienta se descarta.
"""

import json
import re
from dataclasses import dataclass, field

from numeros import sin_respaldo, valores
from procedimientos import resolver_ref

# Referencia de un pasaje tal como la escribe buscar_procedimientos: [documento#p0123#00]
REF_PASAJE = re.compile(r"^\[([a-z0-9-]+#p\d{4}#\d{2,})\]", re.M)
# Cabecera de un parte: [numero | fecha hora | distrito | carretera localización]
CABECERA_PARTE = re.compile(r"^\[([^\]|\s]+) \| (\S+) [^|\]]*\| ([^|\]]+) \|", re.M)
MARCA_REVISION = "revision_automatica"


@dataclass
class Evidencia:
    """Lo que han devuelto las herramientas en la conversación."""

    pasajes: dict[str, str] = field(default_factory=dict)  # referencia y texto
    partes: dict[str, dict] = field(default_factory=dict)
    calculos: dict[str, dict] = field(default_factory=dict)
    preguntas: list[str] = field(default_factory=list)
    consultas: list[dict] = field(default_factory=list)  # herramienta, argumentos y resultado


def reunir_evidencia(messages: list) -> Evidencia:
    evidencia = Evidencia()
    llamadas: dict[str, dict] = {}
    for message in messages:
        tipo = getattr(message, "type", None)
        contenido = message.content if isinstance(message.content, str) else str(message.content)
        if tipo == "human" and not message.additional_kwargs.get(MARCA_REVISION):
            evidencia.preguntas.append(contenido)
        elif tipo == "ai":
            llamadas.update({call["id"]: call["args"] for call in message.tool_calls})
        elif tipo == "tool":
            evidencia.consultas.append(
                {
                    "herramienta": message.name,
                    "argumentos": llamadas.get(message.tool_call_id, {}),
                    "resultado": contenido,
                }
            )
            if message.name == "buscar_procedimientos":
                cabeceras = list(REF_PASAJE.finditer(contenido))
                finales = [match.start() for match in cabeceras[1:]] + [len(contenido)]
                for match, final in zip(cabeceras, finales):
                    # La primera línea es la cabecera: página, destinatario y parecido.
                    _, _, texto = contenido[match.end() : final].partition("\n")
                    evidencia.pasajes[match[1]] = texto
            elif message.name in ("buscar_descripciones", "listar_partes"):
                for numero, fecha, distrito in CABECERA_PARTE.findall(contenido):
                    evidencia.partes[numero] = {"location": distrito.strip(), "date": fecha}
            elif message.name == "calcular" and getattr(message, "artifact", None):
                evidencia.calculos[message.artifact["id"]] = message.artifact
    return evidencia


def _vacia(note: str) -> dict:
    return {
        "note": note,
        "stats": None,
        "incidents": [],
        "actuacion": [],
        "calculos": [],
        "grafico": None,
        "mapa": None,
    }


def _tabla(raw: object) -> dict | None:
    """Tabla de cifras: columnas y filas de texto, todas con el mismo ancho."""
    if not isinstance(raw, dict):
        return None
    columns = [str(name) for name in raw.get("columns") or []]
    rows = []
    for row in raw.get("rows") or []:
        if not isinstance(row, list):
            continue
        cells = ["" if cell is None else str(cell) for cell in row][: len(columns)]
        rows.append(cells + [""] * (len(columns) - len(cells)))
    return {"columns": columns, "rows": rows} if columns and rows else None


def normalizar(raw: str, evidencia: Evidencia) -> dict:
    text = raw.strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return _vacia(text)
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return _vacia("La respuesta del agente no tenía el formato esperado. Repite la pregunta.")

    respuesta = _vacia(str(data.get("note") or "").strip())
    respuesta["stats"] = _tabla(data.get("stats"))
    # Solo dicen cómo dibujar: los datos del gráfico son la tabla y los del mapa, el CSV.
    for clave in ("grafico", "mapa"):
        if isinstance(data.get(clave), dict):
            respuesta[clave] = data[clave]
    descartados = {"partes": 0, "pasos": 0, "cálculos": 0}

    for row in data.get("incidents") or []:
        if not isinstance(row, dict):
            continue
        numero = str(row.get("incident") or "").strip()
        parte = evidencia.partes.get(numero)
        if parte is None:
            descartados["partes"] += 1
            continue
        respuesta["incidents"].append(
            {"incident": numero, **parte, "happened": str(row.get("happened") or "")}
        )

    for row in data.get("actuacion") or []:
        if not isinstance(row, dict) or not str(row.get("paso") or "").strip():
            continue
        ref = str(row.get("ref") or "").strip().strip("[]")
        cita = resolver_ref(ref) if ref in evidencia.pasajes else None
        if cita is None:
            descartados["pasos"] += 1
            continue
        literal = str(row.get("cita") or "").strip()
        respuesta["actuacion"].append({"paso": str(row["paso"]).strip(), "cita": literal, **cita})

    for item in dict.fromkeys(str(item).strip("[] ") for item in data.get("calculos") or []):
        calculo = evidencia.calculos.get(item)
        if calculo is None:
            descartados["cálculos"] += 1
            continue
        cita = resolver_ref(calculo["ref"]) if calculo["ref"] else None
        respuesta["calculos"].append({**calculo, "cita": cita})

    omitidos = [f"{total} {nombre}" for nombre, total in descartados.items() if total]
    if omitidos:
        aviso = f"Se ha omitido lo que no salía de una búsqueda: {', '.join(omitidos)}."
        respuesta["note"] = f"{respuesta['note']} {aviso}".strip()
    return respuesta


def cifras_sin_respaldo(respuesta: dict, evidencia: Evidencia) -> list[str]:
    """Números de la nota, la tabla y los pasos que no aparecen en ninguna herramienta.

    Es una pista para el juez, no un veredicto: «los 3 pasos» también sale aquí.
    """
    conocidos = valores("\n".join(evidencia.preguntas))
    for consulta in evidencia.consultas:
        conocidos |= valores(consulta["resultado"])
    conocidos |= {calculo["resultado"] for calculo in evidencia.calculos.values()}
    textos = [respuesta["note"], *(paso["paso"] for paso in respuesta["actuacion"])]
    if respuesta["stats"]:
        textos += [celda for fila in respuesta["stats"]["rows"] for celda in fila]
    return sin_respaldo("\n".join(textos), conocidos)


def retirar(respuesta: dict, problemas: list[dict]) -> dict:
    """Quita los elementos que el juez sigue dando por malos tras la revisión."""
    claves = {"paso": "actuacion", "parte": "incidents", "calculo": "calculos"}
    fuera: dict[str, set[int]] = {clave: set() for clave in claves.values()}
    for problema in problemas:
        if problema["gravedad"] == "grave" and problema["donde"] in claves:
            fuera[claves[problema["donde"]]].add(problema["numero"] - 1)
        if problema["gravedad"] == "grave" and problema["donde"] == "cifras":
            respuesta = {**respuesta, "stats": None}
    return {
        **respuesta,
        **{
            clave: [item for i, item in enumerate(respuesta[clave]) if i not in indices]
            for clave, indices in fuera.items()
        },
    }
