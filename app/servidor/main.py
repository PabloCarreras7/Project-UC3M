"""API de la aplicación: panel, datasets, resultados, consulta (caso 2.1) y triaje (caso 2.2).

    python -m uvicorn servidor.main:app --port 8001        (desde app/)

El panel solo necesita los CSV de data_clean. El agente de consulta se carga aparte, en segundo
plano, porque tarda y necesita claves: si falla, el resto de la aplicación sigue funcionando.
"""

import asyncio
import json
import logging
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import datos, panel, triaje

logger = logging.getLogger(__name__)
load_dotenv(datos.ROOT / ".env")

RAG = datos.ROOT / "2_1_rag"
RESULTADOS = Path(__file__).with_name("resultados.json")
sys.path.insert(0, str(RAG))

_rag: dict = {"estado": "cargando", "modulo": None, "motivo": ""}
_cerrojo = threading.Lock()


def _cargar_rag():
    """Importa la API del caso 2.1 una sola vez. Devuelve el módulo o lanza el motivo del fallo."""
    with _cerrojo:
        if _rag["estado"] == "cargando":
            try:
                import api as rag_api  # 2_1_rag/api.py

                _rag.update(estado="listo", modulo=rag_api)
            except Exception as error:
                logger.exception("No se ha podido cargar el agente de consulta")
                _rag.update(estado="error", motivo=f"{type(error).__name__}: {error}")
    if _rag["modulo"] is None:
        raise HTTPException(503, f"El agente de consulta no está disponible. {_rag['motivo']}")
    return _rag["modulo"]


@asynccontextmanager
async def _arranque(_: FastAPI):
    datos.activaciones()
    threading.Thread(target=lambda: _intentar(_cargar_rag), daemon=True).start()
    yield


def _intentar(funcion) -> None:
    try:
        funcion()
    except Exception:
        pass


app = FastAPI(title="SAMUR · Panel", lifespan=_arranque)


@app.get("/api/estado")
def estado() -> dict:
    return {
        "consulta": {"estado": _rag["estado"], "motivo": _rag["motivo"]},
        "triaje": triaje.estado(),
    }


@app.get("/api/opciones")
def opciones() -> dict:
    return panel.opciones()


@app.get("/api/panel")
def cifras(
    distrito: int | None = None,
    mes: int | None = Query(None, ge=1, le=12),
    categoria: str | None = None,
    franja: str | None = None,
) -> dict:
    return panel.calcular(distrito, mes, categoria, franja)


@app.get("/api/mapa")
def mapa() -> dict:
    return {"distritos": datos.limites(), "bases": datos.bases(), "hospitales": datos.hospitales()}


@app.get("/api/partes")
def partes() -> list[dict]:
    """Los partes de accidentes que se pueden situar en el mapa (2_1_rag/ubicaciones.py)."""
    from ubicaciones import ficha

    filas = (ficha(fila) for fila in datos.accidentes().to_dict("records"))
    return [fila for fila in filas if fila]


@app.get("/api/resultados")
def resultados() -> dict:
    if not RESULTADOS.exists():
        raise HTTPException(404, "Falta resultados.json: ejecuta python -m servidor.generar_resultados")
    return json.loads(RESULTADOS.read_text(encoding="utf-8"))


@app.get("/api/datasets")
def datasets() -> list[dict]:
    return panel.lista_datasets()


@app.get("/api/datasets/{nombre}")
def filas_dataset(nombre: str, pagina: int = Query(0, ge=0), tam: int = Query(15, ge=1, le=100)) -> dict:
    if nombre not in datos.DATASETS:
        raise HTTPException(404, "Ese dataset no existe.")
    return panel.pagina_dataset(nombre, pagina, tam)


@app.get("/api/datasets/{nombre}/csv")
def descargar_dataset(nombre: str) -> FileResponse:
    if nombre not in datos.DATASETS:
        raise HTTPException(404, "Ese dataset no existe.")
    return FileResponse(datos.LIMPIOS / f"{nombre}.csv", media_type="text/csv", filename=f"{nombre}.csv")


class Pregunta(BaseModel):
    pregunta: str = Field(min_length=1)
    thread_id: str | None = None


@app.post("/api/consulta/chat")
async def chat(body: Pregunta):
    rag_api = await asyncio.to_thread(_cargar_rag)
    return await rag_api.chat(rag_api.ChatIn(pregunta=body.pregunta, thread_id=body.thread_id))


@app.get("/api/consulta/documentos/{doc_id}/paginas/{pagina}")
def pagina_pdf(doc_id: str, pagina: int, ancho: int = Query(1200, ge=200, le=2000)) -> Response:
    return _cargar_rag().pagina_pdf(doc_id, pagina, ancho)


class Relato(BaseModel):
    relato: str = Field(min_length=3)


class Respuesta(BaseModel):
    respuesta: str = Field(min_length=1)


@app.post("/api/triaje")
async def triar(body: Relato) -> dict:
    try:
        return await asyncio.to_thread(triaje.empezar, body.relato)
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error


@app.post("/api/triaje/{sesion}")
async def contestar(sesion: str, body: Respuesta) -> dict:
    try:
        return await asyncio.to_thread(triaje.responder, sesion, body.respuesta)
    except KeyError:
        raise HTTPException(404, "Ese triaje ya no está abierto.") from None
    except RuntimeError as error:
        raise HTTPException(503, str(error)) from error


# En producción la misma API sirve la web ya compilada (npm run build). Va al final: /api manda.
WEB = datos.ROOT / "app" / "dist"
if WEB.exists():
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
