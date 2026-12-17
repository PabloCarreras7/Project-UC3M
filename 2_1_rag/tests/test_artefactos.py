"""Gráfico, mapa y fragmentos, sin red. Los del PDF se saltan si no está descargado."""

import pytest

from artefactos import fichas, grafico, mapa
from numeros import leer_cifra
from tools import DATA
from ubicaciones import situar
from visor import imagen, localizar, paginas

REF = "summa-enfermeria#p0651#02"
FRASE = "Para proceder a la retirada del casco, se necesitan dos personas."
con_pdf = pytest.mark.skipif(not paginas("summa-enfermeria"), reason="PDF sin descargar")


def respuesta(**campos) -> dict:
    return {"stats": None, "incidents": [], "grafico": None, "mapa": None, **campos}


@pytest.mark.parametrize(
    ("celda", "esperado"),
    [
        ("1.625", (1625.0, "")),
        ("13,33 %", (13.33, "%")),
        ("2.5", (2.5, "")),
        ("-3", (-3.0, "")),
        ("3 de 45", None),
        ("12-18", None),
        ("Carabanchel", None),
    ],
)
def test_leer_cifra(celda, esperado):
    assert leer_cifra(celda) == esperado


def test_un_pk_de_tronco_es_exacto_y_un_ramal_aproximado():
    tronco, ramal = situar("10NL40", "M30"), situar("10RA40", "M30")
    assert tronco["lugar"] == "M-30, km 10,4" and not tronco["aproximado"]
    assert ramal["lugar"] == "M-30, ramal del km 10" and ramal["aproximado"]


@pytest.mark.parametrize("codigo", ["99KL00", "98WL10", "", "10N40"])
def test_un_codigo_que_no_es_un_kilometro_no_se_situa(codigo):
    assert situar(codigo, "M30") is None


def test_los_partes_de_tunel_caen_en_el_soterramiento():
    """Los túneles de la M-30 están al sur y al oeste: comprueba el PK con un dato aparte."""
    tunel = DATA[(DATA["ubicacion"] == "TÚNEL") & (DATA["carretera"] == "M30")]["numero_incidencia"]
    puntos = [fichas()[numero] for numero in tunel if numero in fichas()]
    assert len(puntos) > 200
    assert all(40.37 < punto["lat"] < 40.45 for punto in puntos)


def test_las_fichas_estan_en_madrid():
    assert len(fichas()) > 1900
    for punto in fichas().values():
        assert 40.3 < punto["lat"] < 40.6 and -3.85 < punto["lon"] < -3.55


TABLA = {
    "columns": ["distrito", "partes", "%"],
    "rows": [["CENTRO", "1.200", "60,5 %"], ["LATINA", "784", "39,5 %"], ["Total", "1.984", "100 %"]],
}


def test_el_grafico_sale_de_la_tabla_y_sin_el_total():
    salida = grafico(respuesta(stats=TABLA, grafico={"tipo": "sectores", "columnas": ["partes"]}))
    assert salida["tipo"] == "sectores"
    assert [fila["valores"] for fila in salida["filas"]] == [[1200.0], [784.0]]


def test_el_grafico_no_mezcla_unidades_ni_acepta_tipos_raros():
    salida = grafico(respuesta(stats=TABLA, grafico={"tipo": "3d", "columnas": ["partes", "%"]}))
    assert salida["tipo"] == "barras" and salida["series"] == ["partes"]


@pytest.mark.parametrize(
    "tabla",
    [
        None,
        {"columns": ["a", "n"], "rows": [["x", "1"]]},
        {"columns": ["a", "b"], "rows": [["x", "uno"], ["y", "2"]]},
    ],
)
def test_sin_grupos_que_comparar_no_hay_grafico(tabla):
    assert grafico(respuesta(stats=tabla, grafico={"tipo": "barras"})) is None


def test_el_mapa_aplica_los_filtros_sobre_el_csv():
    salida = mapa(respuesta(mapa={"titulo": "Graves", "filtros": {"solo_graves": True}}))
    assert len(salida["partes"]) + salida["sin_situar"] == int((DATA["grave"] == 1).sum())


@pytest.mark.parametrize("filtros", [{"distrito": "ATLANTIS"}, {"con_motos": "quizá"}])
def test_con_filtros_invalidos_el_mapa_usa_los_partes_citados(filtros):
    numero = next(iter(fichas()))
    salida = mapa(respuesta(incidents=[{"incident": numero}], mapa={"filtros": filtros}))
    assert salida["partes"] == [numero] and salida["criterio"] == "Partes de la respuesta"
    assert mapa(respuesta(mapa={"filtros": filtros})) is None


@con_pdf
def test_la_cita_literal_se_senala_en_su_pagina():
    visor = localizar(REF, f"Casco\n{FRASE} Antes se suelta la correa.", "Dos personas", FRASE)
    assert visor["literal"] and visor["texto"] == FRASE
    assert visor["marcas"][0]["pagina"] == 651
    for x0, y0, x1, y1 in visor["marcas"][0]["rects"]:
        assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1


@con_pdf
def test_una_cita_inventada_no_se_da_por_literal():
    visor = localizar(REF, FRASE, "La retirada del casco necesita dos personas", "Se quita tirando fuerte.")
    assert not visor["literal"] and visor["texto"] == FRASE and visor["marcas"]
    assert localizar(REF, FRASE, "Cambiar la rueda", "Nada que ver con esto")["marcas"] == []


@con_pdf
def test_la_pagina_se_dibuja():
    assert imagen("summa-enfermeria", 651, 400).startswith(b"\x89PNG")


def test_un_documento_desconocido_no_abre_nada():
    assert paginas("../../.env") == 0
    assert localizar("no-existe#p0001#00", "x", "y") is None
