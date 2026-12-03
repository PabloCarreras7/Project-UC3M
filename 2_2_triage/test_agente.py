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
    r = AgenteTriaje(modelo="claude-sonnet-5-5", cliente=ClienteSimulado([salida(23)])).triar("No respira")
    assert (r["tipo_id"], r["prioridad"], r["tiempo_objetivo_min"]) == (23, "alta", 6)
    assert r["requiere_medico"] is True and not r["pregunto"] and r["llamadas"] == 1


def test_duda_pregunta_y_resuelve():
    c = ClienteSimulado([salida(30, "baja", [23, 1], ["¿Respira como usted?", "¿Responde?"]),
                         salida(23)])
    r = AgenteTriaje(modelo="claude-sonnet-5-5", cliente=c).triar("Hombre en el suelo", responder=lambda p: "No respira")
    assert r["tipo_id"] == 23 and r["pregunto"] and not r["dudoso"] and r["llamadas"] == 2
    assert "Respuesta: No respira" in c.peticiones[1]["messages"][0]["content"]


def test_sigue_la_duda_elige_el_mas_urgente():
    c = ClienteSimulado([salida(11, "baja", [33], ["¿Desde qué altura?"]), salida(11, "baja", [33])])
    r = AgenteTriaje(modelo="claude-sonnet-5-5", cliente=c).triar("Se ha caído", responder=lambda p: "No lo sé")
    assert r["tipo_id"] == 33 and r["prioridad"] == "alta" and r["dudoso"]


def test_sin_operador_no_pregunta():
    c = ClienteSimulado([salida(11, "baja", [33], ["¿Desde qué altura?"])])
    r = AgenteTriaje(modelo="claude-sonnet-5-5", cliente=c).triar("Se ha caído")
    assert r["tipo_id"] == 33 and r["llamadas"] == 1 and not r["pregunto"]


def test_tipo_inventado_repite_una_vez():
    r = AgenteTriaje(modelo="claude-sonnet-5-5", cliente=ClienteSimulado([salida(99), salida(24)])).triar("Atropello")
    assert r["tipo_id"] == 24 and r["llamadas"] == 2 and not r["pregunto"]


def test_fuera_de_catalogo():
    r = AgenteTriaje(modelo="claude-sonnet-5-5", cliente=ClienteSimulado([salida(None)])).triar("Quiero pedir cita")
    assert r["tipo_id"] is None and r["prioridad"] is None


def test_catalogo_va_en_cache():
    c = ClienteSimulado([salida(23)])
    AgenteTriaje(modelo="claude-sonnet-5-5", cliente=c).triar("x")
    sistema = c.peticiones[0]["system"][0]
    assert sistema["cache_control"] == {"type": "ephemeral"} and "Parada Cardiorespiratoria" in sistema["text"]


class ClienteCompatibleSimulado:
    """Imita el cliente de OpenAI (Gemini o Grok). texto=True responde sin herramienta."""

    def __init__(self, salidas, texto=False):
        self.salidas, self.peticiones, self.texto = list(salidas), [], texto
        self.chat = types.SimpleNamespace(completions=self)

    def create(self, **kw):
        import json
        self.peticiones.append(kw)
        llamada = types.SimpleNamespace(function=types.SimpleNamespace(
            arguments=json.dumps(self.salidas.pop(0))))
        uso = types.SimpleNamespace(prompt_tokens=6000, completion_tokens=100,
                                    prompt_tokens_details=types.SimpleNamespace(cached_tokens=5000))
        if self.texto:
            mensaje = types.SimpleNamespace(tool_calls=None,
                                            content="```json\n" + llamada.function.arguments + "\n```")
        else:
            mensaje = types.SimpleNamespace(tool_calls=[llamada], content=None)
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=mensaje)], usage=uso)


def test_grok():
    c = ClienteCompatibleSimulado([salida(30, "baja", [23], ["¿Respira?"]), salida(23)])
    r = AgenteTriaje(modelo="grok-4.3", cliente=c).triar("Hombre en el suelo", responder=lambda p: "No")
    assert r["tipo_id"] == 23 and r["pregunto"] and r["tokens_cache_leidos"] == 10000
    assert c.peticiones[0]["messages"][0]["role"] == "system"
    # 1000 sin caché a 1,25 + 5000 en caché a 0,20 + 100 de salida a 2,50, por llamada
    assert abs(r["coste_usd"] - 2 * (1000 * 1.25 + 5000 * 0.20 + 100 * 2.50) / 1e6) < 1e-12


def test_gemini():
    c = ClienteCompatibleSimulado([salida(0)])
    r = AgenteTriaje(modelo="gemini-3.8-flash", cliente=c).triar("Quiero pedir cita")
    assert r["tipo_id"] is None  # 0 significa fuera de catálogo
    assert c.peticiones[0]["reasoning_effort"] == "low"
    assert r["coste_usd"] == (1000 * 0.75 + 5000 * 0.075 + 100 * 3.75) / 1e6


def test_gemini_sin_herramienta_lee_el_json_del_texto():
    c = ClienteCompatibleSimulado([salida(24)], texto=True)
    r = AgenteTriaje(modelo="gemini-3.8-flash", cliente=c).triar("Atropello")
    assert r["tipo_id"] == 24 and r["prioridad"] == "alta"


def test_reintento_no_cuenta_en_latencia():
    import time as _time

    import httpx
    import openai

    import agente as mod

    class Saturado(ClienteCompatibleSimulado):
        def __init__(self, salidas):
            super().__init__(salidas)
            self.fallos = 1

        def create(self, **kw):
            if self.fallos:
                self.fallos -= 1
                raise openai.APITimeoutError(request=httpx.Request("POST", "https://x"))
            return super().create(**kw)

    dormir, mod.time.sleep = mod.time.sleep, lambda s: None  # no esperar de verdad
    try:
        r = AgenteTriaje(modelo="gemini-3.1-flash-lite", cliente=Saturado([salida(23)])).triar("x")
    finally:
        mod.time.sleep = dormir
    assert r["tipo_id"] == 23 and r["reintentos"] == 1 and r["latencia_s"] < 1


if __name__ == "__main__":
    pruebas = [f for n, f in sorted(globals().items()) if n.startswith("test_")]
    for f in pruebas:
        f()
        print("ok", f.__name__)
    print(f"{len(pruebas)} pruebas superadas")
