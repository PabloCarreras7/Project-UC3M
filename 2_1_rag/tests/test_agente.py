"""Normalización de la respuesta y ciclo de revisión, con el modelo y el juez simulados."""

import asyncio
import json

import pytest
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

import agent
import juez
from calculo import calcular_expresion
from respuesta import MARCA_REVISION, cifras_sin_respaldo, normalizar, retirar, reunir_evidencia

REF = "summa-enfermeria#p0651#02"
PARTE = "20240101-0001"


def conversacion() -> list:
    calculo = calcular_expresion("Porcentaje", "100 * a / b", {"a": 1, "b": 4}, "%")
    return [
        HumanMessage("¿Qué pasó?"),
        AIMessage(
            "",
            tool_calls=[
                {"name": "listar_partes", "args": {"limite": 1}, "id": "1"},
                {"name": "buscar_procedimientos", "args": {"situacion": "casco"}, "id": "2"},
                {"name": "calcular", "args": {}, "id": "3"},
            ],
        ),
        ToolMessage(
            f"Filtros: ninguno\n\n[{PARTE} | 2024-01-01 10:00:00 | TETUAN | M30 1XL]\nheridos: 0",
            name="listar_partes",
            tool_call_id="1",
        ),
        ToolMessage(f"[{REF}] pág. 651\nDos personas.", name="buscar_procedimientos", tool_call_id="2"),
        ToolMessage("25 %", name="calcular", tool_call_id="3", artifact=calculo),
    ]


def respuesta(**campos) -> str:
    base = {"note": "", "stats": None, "incidents": [], "actuacion": [], "calculos": []}
    return json.dumps({**base, **campos}, ensure_ascii=False)


def test_el_servidor_pone_fecha_distrito_y_cita():
    evidencia = reunir_evidencia(conversacion())
    calc = next(iter(evidencia.calculos))
    salida = normalizar(
        respuesta(
            incidents=[{"incident": PARTE, "location": "OTRO", "date": "1999", "happened": "x"}],
            actuacion=[{"paso": "Dos personas", "ref": f"[{REF}]"}],
            calculos=[calc],
        ),
        evidencia,
    )
    assert salida["incidents"][0]["location"] == "TETUAN"
    assert salida["incidents"][0]["date"] == "2024-01-01"
    assert salida["actuacion"][0]["pagina"] == 651
    assert salida["calculos"][0]["texto"] == "25 %"
    assert salida["note"] == ""


def test_lo_inventado_se_descarta_y_se_dice():
    salida = normalizar(
        respuesta(
            incidents=[{"incident": "20249999-0001", "happened": "x"}],
            actuacion=[{"paso": "x", "ref": "summa-enfermeria#p0001#00"}, {"paso": "x", "ref": "no"}],
            calculos=["calc-00000000"],
        ),
        reunir_evidencia(conversacion()),
    )
    assert not salida["incidents"] and not salida["actuacion"] and not salida["calculos"]
    assert "1 partes, 2 pasos, 1 cálculos" in salida["note"]


@pytest.mark.parametrize("texto", ["hola", "", "{mal", '{"note": 1,}'])
def test_json_roto(texto):
    assert normalizar(texto, reunir_evidencia([]))["incidents"] == []


def test_cifra_que_no_sale_de_las_fuentes():
    evidencia = reunir_evidencia(conversacion())
    assert cifras_sin_respaldo(normalizar(respuesta(note="Son 37"), evidencia), evidencia) == ["37"]
    assert cifras_sin_respaldo(normalizar(respuesta(note="El 25 %"), evidencia), evidencia) == []


def test_la_correccion_no_cuenta_como_pregunta():
    mensajes = [*conversacion(), HumanMessage("corrige", additional_kwargs={MARCA_REVISION: True})]
    assert reunir_evidencia(mensajes).preguntas == ["¿Qué pasó?"]


def test_retirar_quita_solo_lo_grave():
    base = {"note": "", "stats": {"x": 1}, "incidents": ["a", "b"], "actuacion": ["1", "2"], "calculos": []}
    problemas = [
        {"donde": "paso", "numero": 1, "gravedad": "grave"},
        {"donde": "parte", "numero": 2, "gravedad": "leve"},
        {"donde": "cifras", "numero": 0, "gravedad": "grave"},
    ]
    salida = retirar(base, problemas)
    assert (salida["actuacion"], salida["incidents"], salida["stats"]) == (["2"], ["a", "b"], None)


def test_los_resultados_van_en_el_orden_de_las_llamadas():
    mensajes = conversacion()
    desordenados = [*mensajes[:2], mensajes[4], mensajes[2], mensajes[3], AIMessage("fin")]
    assert agent.ordenar_resultados(desordenados) == [*mensajes, AIMessage("fin")]
    assert agent.ordenar_resultados([]) == []


def _turno(monkeypatch, veredictos: list[str]) -> tuple[dict, list]:
    """Ejecuta un turno con un agente que siempre da un paso y un juez con respuestas fijas."""
    recibidos: list = []

    async def redactar(mensaje, config):
        recibidos.append(mensaje)
        yield {"type": "draft", "text": respuesta(actuacion=[{"paso": "x", "ref": REF}])}

    async def juzgar(salida, evidencia):
        estado = veredictos.pop(0)
        grave = {"donde": "paso", "numero": 1, "gravedad": "grave", "explicacion": "e", "correccion": "c"}
        return {"estado": estado, "resumen": "", "problemas": [grave] if estado == "con_problemas" else []}

    class Estado:
        values = {"messages": conversacion()}

    class Agente:
        async def aget_state(self, config):
            return Estado()

    monkeypatch.setattr(agent, "_redactar", redactar)
    monkeypatch.setattr(agent, "juzgar", juzgar)
    monkeypatch.setattr(agent, "agent", Agente())
    return asyncio.run(agent.responder("¿Qué hago?", "t")), recibidos


def test_si_aprueba_no_hay_segunda_vuelta(monkeypatch):
    salida, recibidos = _turno(monkeypatch, ["aprobada"])
    assert len(recibidos) == 1 and salida["juicio"]["correcciones"] == 0 and salida["actuacion"]


def test_un_problema_grave_se_corrige_una_vez(monkeypatch):
    salida, recibidos = _turno(monkeypatch, ["con_problemas", "aprobada"])
    assert len(recibidos) == 2 and recibidos[1].additional_kwargs[MARCA_REVISION]
    assert salida["juicio"] == {"estado": "aprobada", "resumen": "", "problemas": [], "correcciones": 1}


def test_lo_que_sigue_mal_no_llega_al_lector(monkeypatch):
    salida, recibidos = _turno(monkeypatch, ["con_problemas", "con_problemas"])
    assert len(recibidos) == 2 and salida["actuacion"] == []
    assert salida["juicio"]["estado"] == "con_problemas"


def test_un_juez_colgado_no_retiene_la_respuesta(monkeypatch):
    class Colgado:
        async def ainvoke(self, *args, **kwargs):
            await asyncio.sleep(60)

    monkeypatch.setattr(juez, "LIMITE_SEGUNDOS", 0.01)
    evidencia = reunir_evidencia(conversacion())
    juicio = asyncio.run(juez.juzgar(normalizar(respuesta(), evidencia), evidencia, Colgado()))
    assert juicio["estado"] == "sin_revisar"


def test_sin_juez_la_respuesta_lo_dice(monkeypatch):
    salida, _ = _turno(monkeypatch, ["sin_revisar"])
    assert salida["actuacion"] and salida["juicio"]["estado"] == "sin_revisar"


def test_si_falla_la_traduccion_se_ve_el_original(monkeypatch):
    class Roto:
        async def astream(self, mensajes):
            raise RuntimeError("sin servicio")
            yield

    async def reunir():
        return [trozo async for trozo in agent.traducir("I need the total.")]

    monkeypatch.setattr(agent, "traductor", Roto())
    assert asyncio.run(reunir()) == ["I need the total."]
