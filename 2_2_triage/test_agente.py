"""Pruebas del agente sin llamar a la API (cliente simulado).

Uso: python 2_2_triage/test_agente.py
"""
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agente import AgenteTriaje  # noqa: E402


class _Uso:
    input_tokens, output_tokens = 200, 80
    cache_creation_input_tokens, cache_read_input_tokens = 0, 5000


class ClienteSimulado:
    """Devuelve, en orden, las salidas de herramienta que se le pasan."""

    def __init__(self, salidas):
        self.salidas, self.peticiones = list(salidas), []

    @property
    def messages(self):
        return self

    def create(self, **kw):
        self.peticiones.append(kw)
        bloque = types.SimpleNamespace(type="tool_use", input=self.salidas.pop(0))
        return types.SimpleNamespace(content=[bloque], usage=_Uso())


def salida(tipo, confianza="alta", candidatos=(), preguntas=()):
    return {"tipo_id": tipo, "confianza": confianza, "candidatos": list(candidatos),
            "preguntas": list(preguntas), "razon": "prueba"}


def test_clara_sin_preguntas():
    r = AgenteTriaje(cliente=ClienteSimulado([salida(23)])).triar("No respira")
    assert (r["tipo_id"], r["prioridad"], r["tiempo_objetivo_min"]) == (23, "alta", 6)
    assert r["requiere_medico"] is True and not r["pregunto"] and r["llamadas"] == 1


def test_duda_pregunta_y_resuelve():
    c = ClienteSimulado([salida(30, "baja", [23, 1], ["¿Respira como usted?", "¿Responde?"]),
                         salida(23)])
    r = AgenteTriaje(cliente=c).triar("Hombre en el suelo", responder=lambda p: "No respira")
    assert r["tipo_id"] == 23 and r["pregunto"] and not r["dudoso"] and r["llamadas"] == 2
    assert "Respuesta: No respira" in c.peticiones[1]["messages"][0]["content"]


def test_sigue_la_duda_elige_el_mas_urgente():
    c = ClienteSimulado([salida(11, "baja", [33], ["¿Desde qué altura?"]), salida(11, "baja", [33])])
    r = AgenteTriaje(cliente=c).triar("Se ha caído", responder=lambda p: "No lo sé")
    assert r["tipo_id"] == 33 and r["prioridad"] == "alta" and r["dudoso"]


def test_sin_operador_no_pregunta():
    c = ClienteSimulado([salida(11, "baja", [33], ["¿Desde qué altura?"])])
    r = AgenteTriaje(cliente=c).triar("Se ha caído")
    assert r["tipo_id"] == 33 and r["llamadas"] == 1 and not r["pregunto"]


def test_tipo_inventado_repite_una_vez():
    r = AgenteTriaje(cliente=ClienteSimulado([salida(99), salida(24)])).triar("Atropello")
    assert r["tipo_id"] == 24 and r["llamadas"] == 2 and not r["pregunto"]


def test_fuera_de_catalogo():
    r = AgenteTriaje(cliente=ClienteSimulado([salida(None)])).triar("Quiero pedir cita")
    assert r["tipo_id"] is None and r["prioridad"] is None


def test_catalogo_va_en_cache():
    c = ClienteSimulado([salida(23)])
    AgenteTriaje(cliente=c).triar("x")
    sistema = c.peticiones[0]["system"][0]
    assert sistema["cache_control"] == {"type": "ephemeral"} and "Parada Cardiorespiratoria" in sistema["text"]


if __name__ == "__main__":
    pruebas = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for f in pruebas:
        f()
        print("ok", f.__name__)
    print(f"{len(pruebas)} pruebas superadas")
