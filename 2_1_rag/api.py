import json
import logging
import uuid

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import visor
from agent import stream_turn
from artefactos import fichas

logger = logging.getLogger(__name__)

app = FastAPI(title="Accidentes RAG")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatIn(BaseModel):
    pregunta: str = Field(min_length=1)
    thread_id: str | None = None


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/partes")
def partes() -> list[dict]:
    """Todos los partes que se pueden situar en el mapa, con los datos de su tarjeta."""
    return list(fichas().values())


@app.get("/documentos/{doc_id}/paginas/{pagina}")
def pagina_pdf(doc_id: str, pagina: int, ancho: int = Query(1200, ge=200, le=2000)) -> Response:
    """Una página de un procedimiento, dibujada como imagen."""
    if not 1 <= pagina <= visor.paginas(doc_id):
        raise HTTPException(404, "Esa página no existe o el PDF no está descargado.")
    return Response(
        visor.imagen(doc_id, pagina, ancho),
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.post("/chat")
async def chat(body: ChatIn) -> StreamingResponse:
    thread_id = body.thread_id or str(uuid.uuid4())

    async def events():
        yield _sse({"type": "thread", "thread_id": thread_id})
        # La respuesta ya ha empezado con un 200: un fallo a mitad se cuenta como un evento más.
        try:
            async for event in stream_turn(body.pregunta, thread_id):
                yield _sse(event)
        except Exception as error:
            logger.exception("Fallo al responder")
            yield _sse({"type": "error", "text": f"El agente ha fallado ({type(error).__name__})."})
        yield _sse({"type": "done"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
