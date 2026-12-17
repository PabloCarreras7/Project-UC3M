"""Agente de consulta con revisión: el agente redacta, el juez comprueba y, si encuentra
algo grave, el agente corrige una vez. Lo que siga mal después no llega al lector.

    python agent.py "¿Cuántos accidentes graves hubo en la M-30?"
"""

import asyncio
import json
import os
import sys
from collections.abc import AsyncIterator
from pathlib import Path

from deepagents import (
    GeneralPurposeSubagentProfile,
    HarnessProfile,
    create_deep_agent,
    register_harness_profile,
)
from dotenv import load_dotenv
from langchain.agents.middleware import AgentMiddleware
from langchain_anthropic import ChatAnthropic
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

if not os.environ.get("ANTHROPIC_API_KEY"):
    raise RuntimeError("Falta ANTHROPIC_API_KEY en el entorno o en el fichero .env")

from juez import juzgar, pedir_correccion
from respuesta import MARCA_REVISION, normalizar, reunir_evidencia, retirar
from tools import HERRAMIENTAS

NOMBRES = {getattr(tool, "name", None) or tool.__name__ for tool in HERRAMIENTAS}
MODELO = "claude-opus-5-5"
MAX_CORRECCIONES = 1

SYSTEM_PROMPT = """Eres un agente de consulta sobre accidentes de tráfico atendidos en Madrid en 2024.
Tienes dos fuentes y ninguna más: los partes de accidentes, que dicen qué ocurrió, y los
procedimientos médicos oficiales de la Comunidad de Madrid, que dicen cómo actuar.

Partes
- contar_partes: cuántos, totales, medias, porcentajes, comparaciones y rankings. Es exacta.
- listar_partes: «todos los partes que…» y palabras concretas de la descripción (un hospital,
  una calle, fuga, incendio). Pasa en texto_contiene raíces y variantes de escritura.
- buscar_descripciones: qué ocurrió o cómo, por parecido de significado. Devuelve unos pocos.
Si la pregunta fija un distrito, una carretera, unas fechas o la gravedad, pásalo en filtros:
el filtro es exacto y el parecido del texto no.
«Grave» significa heridos graves o víctimas mortales (campo grave), no lo que diga la descripción.
Incluye solo incidentes que respondan a la pregunta.

Cifras
Toda cifra sale de contar_partes, de calcular o de un pasaje. No cuentes partes a mano ni hagas
cuentas de cabeza, aunque sean fáciles: usa calcular, también para los pasos intermedios.
Con una fórmula de un procedimiento, recupera antes el pasaje y pásalo en ref. Si falta un dato
del caso (el peso, la edad), no lo supongas: da la fórmula en un paso y di en la nota qué falta.

Cómo actuar
Usa buscar_procedimientos cuando la pregunta pida cómo actuar o describa un accidente y sus
víctimas. No la uses si solo se piden partes o cifras.
Si la pregunta parte de unos partes, recupéralos primero y saca de ellos la situación:
mecanismo del accidente, víctimas y lesiones.
Haz una búsqueda por cada necesidad asistencial distinta, cuatro como máximo, con una frase en
vocabulario clínico, sin carretera, distrito, fecha ni número de incidencia. Si la víctima es
un motorista, la retirada del casco es una necesidad propia.
Cada paso de «actuacion» sale de un pasaje recuperado que trata de esa situación y lleva su
ref, copiada tal cual de los corchetes del pasaje. Conserva sus condiciones: a quién se aplica,
cuándo y con qué límites. No añadas pasos de tu propio conocimiento ni cites un pasaje que
hable de otra cosa.
Ordena los pasos según se aplican. Los documentos para personal sanitario describen la
actuación profesional; los de población general, primeros auxilios: no los mezcles sin decirlo.
Si ningún pasaje responde, deja «actuacion» vacía y dilo en la nota.

Tu mensaje final es únicamente este JSON, sin markdown. Las listas pueden ir vacías:
{
  "note": "la respuesta en una o dos frases, con la cifra si la pregunta pide una; cadena vacía si lo demás basta",
  "stats": {
    "columns": ["nombre de cada columna"],
    "rows": [["una fila por grupo, con un valor por columna"]]
  },
  "incidents": [
    {"incident": "numero_incidencia", "happened": "qué ocurrió, en una o dos frases"}
  ],
  "actuacion": [
    {"paso": "qué hacer, en una o dos frases fieles al pasaje", "ref": "referencia del pasaje"}
  ],
  "calculos": ["identificador calc-… de cada cuenta que el lector deba ver"]
}
stats es la tabla de un desglose o una comparación; pon null si no la hay."""



def ordenar_resultados(messages: list) -> list:
    """Coloca los resultados de herramientas en el orden en que se pidieron."""
    ordenados: list = []
    i = 0
    while i < len(messages):
        fin = i
        while fin < len(messages) and messages[fin].type == "tool":
            fin += 1
        if fin == i:
            ordenados.append(messages[i])
            i += 1
            continue
        llamadas = getattr(ordenados[-1], "tool_calls", None) if ordenados else None
        posicion = {call["id"]: orden for orden, call in enumerate(llamadas or [])}
        ordenados += sorted(
            messages[i:fin], key=lambda item: posicion.get(item.tool_call_id, len(posicion))
        )
        i = fin
    return ordenados


class OrdenEstable(AgentMiddleware):
    """Envía siempre el mismo historial.

    Al retomar una conversación, LangGraph puede devolver los resultados de búsquedas paralelas
    en otro orden. Claude Opus 5.5 comprueba que el historial no ha cambiado y, si cambia,
    rechaza la petición: sin esto, la segunda pregunta de una conversación falla con un 400.
    """

    def wrap_model_call(self, request, handler):
        return handler(request.override(messages=ordenar_resultados(request.messages)))

    async def awrap_model_call(self, request, handler):
        return await handler(request.override(messages=ordenar_resultados(request.messages)))


# Deep Agents añade herramientas de ficheros y un subagente que este caso no usa: se quitan.
register_harness_profile(
    f"anthropic:{MODELO}",
    HarnessProfile(
        excluded_tools=frozenset(
            {"ls", "read_file", "write_file", "edit_file", "delete", "glob", "grep", "execute", "write_todos"}
        ),
        general_purpose_subagent=GeneralPurposeSubagentProfile(enabled=False),
    ),
)

agent = create_deep_agent(
    model=ChatAnthropic(
        model=MODELO,
        thinking={"type": "adaptive", "display": "summarized"},
        effort="medium",
        max_tokens=16000,
    ),
    tools=HERRAMIENTAS,
    system_prompt=SYSTEM_PROMPT,
    middleware=[OrdenEstable()],
    checkpointer=MemorySaver(),
)


def _parts(content: object):
    if isinstance(content, str):
        if content:
            yield ("text", content)
        return
    if not isinstance(content, list):
        return
    for block in content:
        if isinstance(block, str):
            if block:
                yield ("text", block)
            continue
        if not isinstance(block, dict):
            continue
        kind = block.get("type")
        if kind in ("thinking", "reasoning"):
            piece = block.get("thinking") or block.get("reasoning") or ""
            if piece:
                yield ("thinking", piece)
        elif kind == "text":
            piece = block.get("text") or ""
            if piece:
                yield ("text", piece)


async def _redactar(mensaje: HumanMessage, config: dict) -> AsyncIterator[dict]:
    """Una pasada del agente: emite pensamiento, llamadas a herramientas y el borrador."""
    seen_thinking = ""
    answer_text = ""
    async for event in agent.astream_events(
        {"messages": [mensaje]},
        config=config,
        version="v2",
    ):
        name = event.get("event")
        tool_name = event.get("name")
        # Las herramientas pueden ir en paralelo: el id empareja cada inicio con su final.
        if name == "on_tool_start" and tool_name in NOMBRES:
            yield {"type": "tool", "status": "start", "name": tool_name, "id": event["run_id"]}
        elif name in ("on_tool_end", "on_tool_error") and tool_name in NOMBRES:
            yield {"type": "tool", "status": "end", "name": tool_name, "id": event["run_id"]}
        elif name == "on_chat_model_stream":
            chunk = event.get("data", {}).get("chunk")
            for kind, piece in _parts(getattr(chunk, "content", None)):
                if kind != "thinking" or not piece:
                    continue
                if piece.startswith(seen_thinking):
                    extra = piece[len(seen_thinking) :]
                    seen_thinking = piece
                else:
                    extra = piece
                    seen_thinking += piece
                if extra:
                    yield {"type": "thinking", "text": extra}
        elif name == "on_chat_model_end":
            output = event.get("data", {}).get("output")
            thinking_parts: list[str] = []
            text_parts: list[str] = []
            for kind, piece in _parts(getattr(output, "content", None)):
                if kind == "thinking":
                    thinking_parts.append(piece)
                else:
                    text_parts.append(piece)
            joined_thinking = "".join(thinking_parts)
            if joined_thinking.startswith(seen_thinking):
                extra = joined_thinking[len(seen_thinking) :]
                seen_thinking = joined_thinking
            elif joined_thinking and joined_thinking not in seen_thinking:
                extra = joined_thinking
                seen_thinking += joined_thinking
            else:
                extra = ""
            if extra:
                yield {"type": "thinking", "text": extra}
            joined_text = "".join(text_parts).strip()
            if joined_text:
                answer_text = joined_text
    yield {"type": "draft", "text": answer_text}


async def stream_turn(pregunta: str, thread_id: str) -> AsyncIterator[dict]:
    """Emite pensamiento, herramientas, cada revisión del juez y la respuesta final."""
    config = {"configurable": {"thread_id": thread_id}}
    mensaje = HumanMessage(pregunta)
    for ronda in range(MAX_CORRECCIONES + 1):
        borrador = ""
        async for event in _redactar(mensaje, config):
            if event["type"] == "draft":
                borrador = event["text"]
            else:
                yield event
        state = await agent.aget_state(config)
        evidencia = reunir_evidencia(state.values.get("messages", []))
        respuesta = normalizar(borrador, evidencia)

        revision = f"juez-{thread_id}-{len(evidencia.preguntas)}-{ronda}"
        yield {"type": "tool", "status": "start", "name": "juez", "id": revision}
        juicio = await juzgar(respuesta, evidencia)
        yield {"type": "tool", "status": "end", "name": "juez", "id": revision}
        if juicio["estado"] != "con_problemas" or ronda == MAX_CORRECCIONES:
            break
        mensaje = HumanMessage(
            pedir_correccion(juicio), additional_kwargs={MARCA_REVISION: True}
        )

    if juicio["estado"] == "con_problemas":
        respuesta = retirar(respuesta, juicio["problemas"])
    yield {"type": "answer", **respuesta, "juicio": {**juicio, "correcciones": ronda}}


async def responder(pregunta: str, thread_id: str = "cli") -> dict:
    """Devuelve la respuesta revisada a una pregunta, sin los pasos intermedios."""
    respuesta: dict = {}
    async for event in stream_turn(pregunta, thread_id):
        if event["type"] == "answer":
            respuesta = {clave: valor for clave, valor in event.items() if clave != "type"}
    return respuesta


if __name__ == "__main__":
    pregunta = " ".join(sys.argv[1:]) or input("Pregunta: ")
    print(json.dumps(asyncio.run(responder(pregunta)), ensure_ascii=False, indent=2))
