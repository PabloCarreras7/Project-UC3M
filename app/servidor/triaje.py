"""Triaje por pasos para la web, con el agente del caso 2.2 tal como está.

`AgenteTriaje.triar` pide la respuesta de quien llama con una función. Aquí esa función espera a
que el operador conteste en el navegador: el triaje corre en un hilo, se detiene en la pregunta y
sigue cuando llega la respuesta.
"""

import os
import queue
import sys
import threading
import uuid
from functools import lru_cache

from . import datos

CARPETA = datos.ROOT / "2_2_triage"
ESPERA_OPERADOR = 600  # segundos que se guarda un triaje a medias
ESPERA_MODELO = 120


def modelo() -> str | None:
    """El modelo que pide TRIAJE_MODELO o, si no, el primero para el que hay clave."""
    if os.environ.get("TRIAJE_MODELO"):
        return os.environ["TRIAJE_MODELO"]
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini-3.1-flash-lite"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "claude-haiku-5-5"
    return None


@lru_cache(maxsize=1)
def _agente():
    if not (CARPETA / "agente.py").exists():
        raise RuntimeError("Falta 2_2_triage/agente.py (rama 2-2-agente-triaje).")
    elegido = modelo()
    if elegido is None:
        raise RuntimeError("Falta GEMINI_API_KEY o ANTHROPIC_API_KEY en el fichero .env.")
    if str(CARPETA) not in sys.path:
        sys.path.insert(0, str(CARPETA))
    from agente import AgenteTriaje

    return AgenteTriaje(modelo=elegido)


def estado() -> dict:
    try:
        return {"disponible": True, "modelo": _agente().modelo}
    except Exception as error:
        return {"disponible": False, "motivo": str(error)}


class _Sesion:
    def __init__(self, relato: str):
        self.eventos: queue.Queue = queue.Queue()
        self.respuestas: queue.Queue = queue.Queue()
        threading.Thread(target=self._triar, args=(relato,), daemon=True).start()

    def _triar(self, relato: str) -> None:
        try:
            self.eventos.put(("resultado", _agente().triar(relato, responder=self._preguntar)))
        except Exception as error:
            self.eventos.put(("error", f"{type(error).__name__}: {error}"))

    def _preguntar(self, preguntas: list[str]) -> str:
        self.eventos.put(("preguntas", preguntas))
        try:
            return self.respuestas.get(timeout=ESPERA_OPERADOR)
        except queue.Empty:
            raise TimeoutError("El operador no ha contestado a tiempo.") from None


_sesiones: dict[str, _Sesion] = {}


def _siguiente(clave: str) -> dict:
    """Espera a que el triaje pregunte o termine."""
    sesion = _sesiones[clave]
    try:
        tipo, dato = sesion.eventos.get(timeout=ESPERA_MODELO)
    except queue.Empty:
        tipo, dato = "error", "El modelo no ha respondido a tiempo."
    if tipo == "preguntas":
        return {"sesion": clave, "preguntas": dato}
    del _sesiones[clave]
    if tipo == "error":
        raise RuntimeError(dato)
    limpio = {k: (None if isinstance(v, float) and v != v else v) for k, v in dato.items()}
    return {"sesion": None, "resultado": limpio | {"modelo": _agente().modelo}}


def empezar(relato: str) -> dict:
    _agente()  # falla aquí, y no en el hilo, si falta la clave o el agente
    clave = uuid.uuid4().hex
    _sesiones[clave] = _Sesion(relato)
    return _siguiente(clave)


def responder(clave: str, respuesta: str) -> dict:
    if clave not in _sesiones:
        raise KeyError(clave)
    _sesiones[clave].respuestas.put(respuesta)
    return _siguiente(clave)
