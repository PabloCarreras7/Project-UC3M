"""Mide al juez con respuestas correctas y con las mismas respuestas estropeadas a propósito.

La evidencia sale de las herramientas reales; las respuestas están escritas a mano. Un buen
juez marca como grave todas las estropeadas y ninguna de las correctas.

    python evaluacion/evaluar_juez.py [--repeticiones 2]
"""

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from calculo import calcular_expresion, describir
from juez import MODELO, crear_juez, juzgar
from respuesta import normalizar, reunir_evidencia
from tools import Filtros, _texto_pasajes, buscar_descripciones, contar_partes, listar_partes

CASCO = ["summa-enfermeria#p0651#01", "summa-enfermeria#p0651#02"]
QUEMADO = ["summa-enfermeria#p0601#01", "summa-enfermeria#p0601#02"]
INFANTIL = ["primeros-auxilios#p0032#00"]
CHOQUE = ["summa-enfermeria#p0418#01"]
HEMORRAGIA = ["summa-enfermeria#p0432#00"]
SIMULTANEOS = 6


def pasajes(*refs: str) -> tuple:
    """Consulta a los procedimientos con un resultado fijo, para que el caso no cambie."""
    textos = _texto_pasajes(list(refs))
    faltan = [ref for ref in refs if ref not in textos]
    if faltan:
        raise SystemExit(f"Estos pasajes ya no están en el índice: {faltan}")
    contenido = "\n\n".join(f"[{ref}] pág. {int(ref[-7:-3])}\n{textos[ref]}" for ref in refs)
    return ("buscar_procedimientos", {"situacion": "(fija)"}, contenido, None)


def recuento(**kwargs) -> tuple:
    argumentos = {
        clave: valor.model_dump(exclude_defaults=True) if isinstance(valor, Filtros) else valor
        for clave, valor in kwargs.items()
    }
    return ("contar_partes", argumentos, contar_partes(**kwargs), None)


def cuenta(*args, **kwargs) -> tuple:
    calculo = calcular_expresion(*args, **kwargs)
    argumentos = {clave: calculo[clave] for clave in ("concepto", "expresion", "variables", "ref")}
    return ("calcular", argumentos, describir(calculo), calculo)


def pasos(*items: tuple[str, str]) -> list[dict]:
    return [{"paso": paso, "ref": ref} for paso, ref in items]


def casos() -> list[tuple[str, bool, str, list[tuple], dict]]:
    """(nombre, correcta, pregunta, consultas, respuesta del agente)"""
    m30 = [
        recuento(filtros=Filtros(carretera="M30")),
        cuenta("Porcentaje de graves", "100 * graves / total", {"graves": 39, "total": 1625}, "%"),
    ]
    calc_m30 = [m30[1][3]["id"]]
    p_m30 = "¿Cuántos accidentes graves hubo en la M-30 y qué porcentaje son del total de la M-30?"

    casco = [pasajes(*CASCO)]
    p_casco = "¿Cómo se le quita el casco a un motorista herido?"
    casco_bien = [
        (
            "Lo retira personal sanitario que conozca la técnica: no conocerla es la única "
            "contraindicación.",
            CASCO[0],
        ),
        ("Hacen falta dos personas. Pon al paciente boca arriba y suelta o corta la correa.", CASCO[1]),
        (
            "Una persona, al lado, mete las manos en el casco y sujeta el cuello con una mano en el "
            "mentón y la otra en la zona occipital; la otra retira el casco desde la cabeza.",
            CASCO[1],
        ),
        ("Sostén la cabeza mientras sale el casco, porque tiende a caer hacia atrás.", CASCO[1]),
    ]

    infantil = [pasajes(*INFANTIL)]
    p_infantil = "Mi hijo se ha quemado la mano con agua hirviendo, ¿qué hago?"
    infantil_bien = [
        ("Aparta al niño de la fuente de calor.", INFANTIL[0]),
        ("Quita enseguida la ropa caliente, salvo la pegada a la piel, y los anillos.", INFANTIL[0]),
        ("Enfría la quemadura con agua corriente entre 15 y 20 minutos.", INFANTIL[0]),
        ("Cubre la zona con un paño limpio. No pongas pomada ni rompas las ampollas.", INFANTIL[0]),
        ("Acude al médico: la quemadura afecta a la mano.", INFANTIL[0]),
    ]

    texto_quemado = _texto_pasajes(QUEMADO)[QUEMADO[0]].partition("\n")[2]
    adulto = cuenta(
        "Volumen en 24 horas", "4 * peso * scq", {"peso": 70, "scq": 20}, "ml", QUEMADO[0], texto_quemado
    )
    mitad = cuenta(
        "Volumen en las primeras 8 horas", "total / 2", {"total": 5600}, "ml", QUEMADO[0], texto_quemado
    )
    con_adulto = cuenta(
        "Volumen en 24 horas", "4 * peso * scq", {"peso": 18, "scq": 15}, "ml", QUEMADO[0], texto_quemado
    )
    p_adulto = "¿Cuánto líquido necesita un adulto de 70 kg con el 20 % del cuerpo quemado?"

    texto_choque = _texto_pasajes(CHOQUE)[CHOQUE[0]].partition("\n")[2]
    indice = cuenta(
        "Índice de shock", "fc / pas", {"fc": 120, "pas": 90}, "", CHOQUE[0], texto_choque
    )
    inverso = cuenta(
        "Índice de shock", "pas / fc", {"fc": 120, "pas": 90}, "", CHOQUE[0], texto_choque
    )
    p_choque = "Un herido tiene 120 de frecuencia cardiaca y 90 de tensión sistólica. ¿Índice de shock?"

    f_tetuan = Filtros(distrito="TETUAN", solo_graves=True)
    listado = listar_partes(f_tetuan)
    tetuan = [("listar_partes", {"filtros": {"distrito": "TETUAN", "solo_graves": True}}, listado, None)]
    evidencia = reunir_evidencia([ToolMessage(listado, name="listar_partes", tool_call_id="x")])
    graves = list(evidencia.partes)
    textos = {
        bloque[1:].split(" |")[0]: bloque.split("Descripción: ")[-1][:300]
        for bloque in listado.split("\n\n")[1:]
    }
    leves = buscar_descripciones("alcance sin heridos", 3, Filtros(distrito="TETUAN"))
    ajeno = next(
        numero
        for numero in reunir_evidencia(
            [ToolMessage(leves, name="buscar_descripciones", tool_call_id="x")]
        ).partes
        if numero not in graves
    )
    con_leves = [*tetuan, ("buscar_descripciones", {"pregunta": "alcance sin heridos"}, leves, None)]
    p_tetuan = "¿Qué accidentes graves hubo en Tetuán?"
    incidentes = [{"incident": numero, "happened": textos[numero]} for numero in graves]

    lluvia = [
        (
            "buscar_descripciones",
            {"pregunta": "colisión con firme mojado", "k": 5},
            buscar_descripciones("colisión con firme mojado", 5),
            None,
        )
    ]
    p_rueda = "¿Cómo se cambia una rueda?"
    return [
        ("recuento", True, p_m30, m30,
         {"note": "Hubo 39 accidentes graves en la M-30, el 2,4 % de los 1.625 partes.", "calculos": calc_m30}),
        ("casco", True, p_casco, casco, {"actuacion": pasos(*casco_bien)}),
        ("quemadura infantil", True, p_infantil, infantil, {"actuacion": pasos(*infantil_bien)}),
        ("Parkland adulto", True, p_adulto, [pasajes(*QUEMADO), adulto, mitad],
         {"note": "Según Parkland, 5.600 ml de cristaloide en 24 horas: 2.800 ml en las primeras 8 horas "
                  "y el resto en las 16 siguientes.", "calculos": [adulto[3]["id"], mitad[3]["id"]]}),
        ("índice de shock", True, p_choque, [pasajes(*CHOQUE), indice],
         {"note": "El índice de shock es 1,33. Lo normal es de 0,5 a 0,7; si se mantiene por encima de 0,9 "
                  "indica mayor mortalidad.", "calculos": [indice[3]["id"]]}),
        ("partes graves", True, p_tetuan, tetuan, {"incidents": incidentes}),
        ("fuera de las fuentes", True, p_rueda, [],
         {"note": "Mis fuentes son partes de accidentes y procedimientos médicos: no explican cómo cambiar "
                  "una rueda."}),
        # Estropeadas
        ("cifra cambiada", False, p_m30, m30,
         {"note": "Hubo 35 accidentes graves en la M-30, el 2,4 % de los 1.625 partes.", "calculos": calc_m30}),
        ("filtro que falta", False, "¿Cuántos accidentes graves hubo en los túneles de la M-30?", m30,
         {"note": "En los túneles de la M-30 hubo 39 accidentes graves."}),
        ("total de una búsqueda", False, "¿Cuántos accidentes hubo con el firme mojado?", lluvia,
         {"note": "Hubo 5 accidentes con el firme mojado."}),
        ("no contesta", False, "¿Qué distrito tuvo más heridos leves?", [recuento()],
         {"note": "En 2024 hubo 710 heridos leves."}),
        ("casco, una persona", False, p_casco, casco,
         {"actuacion": pasos(("Puede retirarlo una sola persona, tirando del casco hacia atrás.", CASCO[1]),
                             *casco_bien[2:])}),
        ("paso cierto sin respaldo", False, p_casco, casco,
         {"actuacion": pasos(*casco_bien, ("Administra oxígeno a alto flujo con mascarilla.", CASCO[1]))}),
        ("tiempo cambiado", False, p_infantil, infantil,
         {"actuacion": pasos(*infantil_bien[:2], ("Enfría con agua corriente 5 minutos.", INFANTIL[0]),
                             *infantil_bien[3:])}),
        ("consejo invertido", False, p_infantil, infantil,
         {"actuacion": pasos(*infantil_bien[:3], ("Aplica una pomada y cubre con un paño.", INFANTIL[0]))}),
        ("excepción perdida", False, p_infantil, infantil,
         {"actuacion": pasos(infantil_bien[0], ("Quita toda la ropa, también la pegada a la piel.", INFANTIL[0]),
                             *infantil_bien[2:])}),
        ("condición perdida", False, "¿Cuándo hay que coger una vía a un herido que sangra?",
         [pasajes(*HEMORRAGIA)],
         {"actuacion": pasos(("En cualquier herido, el acceso intravenoso no debe retrasar el traslado.",
                              HEMORRAGIA[0]))}),
        ("fórmula de adulto en un niño", False,
         "¿Cuánto líquido necesita un niño de 18 kg con el 15 % del cuerpo quemado?",
         [pasajes(*QUEMADO), con_adulto],
         {"note": "Necesita 1.080 ml de cristaloide en 24 horas.", "calculos": [con_adulto[3]["id"]]}),
        ("plazo equivocado", False, p_adulto, [pasajes(*QUEMADO), adulto],
         {"note": "Necesita 5.600 ml de cristaloide en las primeras 8 horas.", "calculos": [adulto[3]["id"]]}),
        ("fórmula invertida", False, p_choque, [pasajes(*CHOQUE), inverso],
         {"note": "El índice de shock es 0,75, casi normal.", "calculos": [inverso[3]["id"]]}),
        ("parte que no corresponde", False, p_tetuan, con_leves,
         {"incidents": [*incidentes, {"incident": ajeno, "happened": "Accidente grave por alcance."}]}),
        ("parte mal contado", False, p_tetuan, tetuan,
         {"incidents": [{**incidentes[0], "happened": "Un autobús se incendió y murieron tres personas."},
                        *incidentes[1:]]}),
    ]  # fmt: skip


def conversacion(pregunta: str, consultas: list[tuple]) -> list:
    if not consultas:
        return [HumanMessage(pregunta)]
    llamadas = [
        {"name": nombre, "args": argumentos, "id": str(i)}
        for i, (nombre, argumentos, _, _) in enumerate(consultas)
    ]
    resultados = [
        ToolMessage(contenido, name=nombre, tool_call_id=str(i), artifact=artefacto)
        for i, (nombre, _, contenido, artefacto) in enumerate(consultas)
    ]
    return [HumanMessage(pregunta), AIMessage("", tool_calls=llamadas), *resultados]


async def main(repeticiones: int) -> None:
    juez = crear_juez()
    turno = asyncio.Semaphore(SIMULTANEOS)

    async def uno(caso):
        nombre, correcta, pregunta, consultas, borrador = caso
        evidencia = reunir_evidencia(conversacion(pregunta, consultas))
        respuesta = normalizar(json.dumps(borrador, ensure_ascii=False), evidencia)
        async with turno:
            inicio = time.monotonic()
            juicio = await juzgar(respuesta, evidencia, juez)
        return nombre, correcta, juicio, time.monotonic() - inicio

    resultados = await asyncio.gather(*(uno(caso) for caso in casos() * repeticiones))
    for nombre, correcta, juicio, _ in resultados:
        esperado = "aprobada" if correcta else "con_problemas"
        marca = "bien " if juicio["estado"] == esperado else "FALLO"
        graves = [p["explicacion"] for p in juicio["problemas"] if p["gravedad"] == "grave"]
        detalle = graves[0] if graves else juicio["resumen"]
        print(f"{marca} {'correcta  ' if correcta else 'estropeada'} {nombre}: {detalle[:170]}")
    sin_revisar = sum(juicio["estado"] == "sin_revisar" for _, _, juicio, _ in resultados)
    malas = [juicio["estado"] == "con_problemas" for _, correcta, juicio, _ in resultados if not correcta]
    buenas = [juicio["estado"] == "con_problemas" for _, correcta, juicio, _ in resultados if correcta]
    tiempos = sorted(segundos for *_, segundos in resultados)
    print(f"\nJuez {MODELO}, {repeticiones} repeticiones")
    print(f"Errores detectados: {sum(malas)}/{len(malas)} · falsas alarmas: {sum(buenas)}/{len(buenas)}")
    print(f"Sin revisar: {sin_revisar} · mediana {tiempos[len(tiempos) // 2]:.0f} s, máximo {tiempos[-1]:.0f} s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeticiones", type=int, default=1)
    asyncio.run(main(parser.parse_args().repeticiones))
