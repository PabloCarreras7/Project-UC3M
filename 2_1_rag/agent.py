import json
import os
import re
import sys
from collections.abc import AsyncIterator
from pathlib import Path

from dotenv import load_dotenv
from langchain_anthropic import ChatAnthropic
from langgraph.checkpoint.memory import MemorySaver
from deepagents import create_deep_agent

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

if not os.environ.get("ANTHROPIC_API_KEY"):
    raise RuntimeError("Falta ANTHROPIC_API_KEY en el entorno o en el fichero .env")

from procedimientos import resolver_ref
from tools import buscar_descripciones, buscar_procedimientos

HERRAMIENTAS = ("buscar_descripciones", "buscar_procedimientos")
# Referencia de un pasaje tal como la escribe buscar_procedimientos: [documento#p0123#00]
REF_PASAJE = re.compile(r"\[([a-z0-9-]+#p\d{4}#\d{2,})\]")

SYSTEM_PROMPT = """Eres un agente de consulta sobre accidentes de tráfico atendidos en Madrid.
Tienes dos fuentes y ninguna más:
- buscar_descripciones: los partes de accidentes. Dicen qué ocurrió.
- buscar_procedimientos: procedimientos médicos oficiales de la Comunidad de Madrid. Dicen cómo actuar.

Partes
Llama a buscar_descripciones antes de responder sobre accidentes.
Cada informe trae la fila completa del parte: lugar, vehículos, heridos, gravedad y descripción.
Si la pregunta fija un distrito, una carretera, unas fechas o la gravedad, pásalo como filtro
de la herramienta: el filtro es exacto y el parecido del texto no.
«Grave» significa heridos graves o víctimas mortales (campo grave), no lo que diga la descripción.
No calcules totales ni medias: la herramienta encuentra informes parecidos, no cuenta filas.
Incluye solo incidentes que respondan a la pregunta.

Cómo actuar
Usa buscar_procedimientos cuando la pregunta pida cómo actuar o describa un accidente y sus
víctimas. No la uses si solo se piden partes.
Si la pregunta parte de unos partes, recupéralos primero y saca de ellos la situación:
mecanismo del accidente, víctimas y lesiones.
Haz una búsqueda por cada necesidad asistencial distinta, tres como máximo, con una frase en
vocabulario clínico, sin carretera, distrito, fecha ni número de incidencia.
Cada paso de «actuacion» sale de un pasaje recuperado que trata de esa situación y lleva su
ref, copiada tal cual de los corchetes del pasaje. No añadas pasos de tu propio conocimiento
ni cites un pasaje que hable de otra cosa.
Ordena los pasos según se aplican. Los documentos para personal sanitario describen la
actuación profesional; los de población general, primeros auxilios: no los mezcles sin decirlo.
Si ningún pasaje responde, deja «actuacion» vacía y dilo en la nota.

Tu mensaje final es únicamente este JSON, sin markdown. Las dos listas pueden ir vacías:
{
  "note": "una frase si hace falta aclarar algo, si no cadena vacía",
  "incidents": [
    {
      "incident": "numero_incidencia",
      "location": "distrito",
      "date": "fecha",
      "happened": "qué ocurrió, en una o dos frases"
    }
  ],
  "actuacion": [
    {
      "paso": "qué hacer, en una o dos frases fieles al pasaje",
      "ref": "referencia del pasaje"
    }
  ]
}"""

agent = create_deep_agent(
    model=ChatAnthropic(
        model="claude-opus-5-5",
        thinking={"type": "adaptive", "display": "summarized"},
        effort="medium",
        max_tokens=16000,
    ),
    tools=[buscar_descripciones, buscar_procedimientos],
    system_prompt=SYSTEM_PROMPT,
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


def refs_recuperadas(messages: list) -> set[str]:
    """Referencias que buscar_procedimientos ha devuelto en la conversación."""
    refs: set[str] = set()
    for message in messages:
        if getattr(message, "type", None) != "tool" or message.name != "buscar_procedimientos":
            continue
        content = message.content if isinstance(message.content, str) else str(message.content)
        refs.update(REF_PASAJE.findall(content))
    return refs


def parse_answer(raw: str, refs_validas: set[str] | None = None) -> dict:
    """Normaliza el JSON del modelo. La cita de cada paso la pone el servidor, no el modelo:
    un paso cuya ref no existe o no salió de una búsqueda se descarta."""
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return {"note": text, "incidents": [], "actuacion": []}
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return {"note": text, "incidents": [], "actuacion": []}
    incidents = []
    for row in data.get("incidents") or []:
        if not isinstance(row, dict):
            continue
        incidents.append(
            {
                "incident": str(row.get("incident") or ""),
                "location": str(row.get("location") or ""),
                "date": str(row.get("date") or ""),
                "happened": str(row.get("happened") or ""),
            }
        )
    actuacion = []
    descartados = 0
    for row in data.get("actuacion") or []:
        if not isinstance(row, dict) or not str(row.get("paso") or "").strip():
            continue
        ref = str(row.get("ref") or "").strip().strip("[]")
        cita = resolver_ref(ref)
        if cita is None or (refs_validas is not None and ref not in refs_validas):
            descartados += 1
            continue
        actuacion.append({"paso": str(row["paso"]).strip(), **cita})
    note = str(data.get("note") or "")
    if descartados:
        aviso = f"Se han omitido {descartados} pasos que no citaban un pasaje recuperado."
        note = f"{note} {aviso}".strip()
    return {"note": note, "incidents": incidents, "actuacion": actuacion}


async def stream_turn(pregunta: str, thread_id: str) -> AsyncIterator[dict]:
    """Emite pensamiento, llamadas a herramientas y la respuesta final."""
    seen_thinking = ""
    answer_text = ""
    config = {"configurable": {"thread_id": thread_id}}
    async for event in agent.astream_events(
        {"messages": [{"role": "user", "content": pregunta}]},
        config=config,
        version="v2",
    ):
        name = event.get("event")
        tool_name = event.get("name")
        # Las dos herramientas pueden ir en paralelo: el id empareja cada inicio con su final.
        if name == "on_tool_start" and tool_name in HERRAMIENTAS:
            yield {"type": "tool", "status": "start", "name": tool_name, "id": event["run_id"]}
        elif name in ("on_tool_end", "on_tool_error") and tool_name in HERRAMIENTAS:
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
    state = await agent.aget_state(config)
    refs = refs_recuperadas(state.values.get("messages", []))
    yield {"type": "answer", **parse_answer(answer_text, refs)}


def responder(pregunta: str, thread_id: str = "cli") -> dict:
    """Devuelve la respuesta del agente a una pregunta, ya normalizada."""
    result = agent.invoke(
        {"messages": [{"role": "user", "content": pregunta}]},
        config={"configurable": {"thread_id": thread_id}},
    )
    text = "\n".join(piece for kind, piece in _parts(result["messages"][-1].content) if kind == "text")
    return parse_answer(text, refs_recuperadas(result["messages"]))


if __name__ == "__main__":
    pregunta = " ".join(sys.argv[1:]) or input("Pregunta: ")
    print(json.dumps(responder(pregunta), ensure_ascii=False, indent=2))
