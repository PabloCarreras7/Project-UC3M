"""Recuentos, filtros y ordenación de pasajes. Los totales se comprueban contra el CSV."""

from types import SimpleNamespace

import pytest

import tools
from embeddings import load_rows
from tools import Filtros, buscar_descripciones, buscar_procedimientos, contar_partes, listar_partes

CSV = load_rows()


def test_recuento_con_filtro():
    esperados = CSV[CSV["carretera"] == "M30"]
    salida = contar_partes(Filtros(carretera="m-30"))
    assert f"Partes: {len(esperados)} de {len(CSV)}" in salida
    assert f"partes graves: {int(esperados['grave'].sum())}" in salida


def test_el_desglose_suma_el_total():
    filas = contar_partes(agrupar_por="distrito").split("\n\n")[1].splitlines()[1:]
    assert sum(int(fila.split(" | ")[1]) for fila in filas) == len(CSV)


def test_media_y_huecos():
    salida = contar_partes(medir="vehiculos_implicados")
    assert "media de vehiculos_implicados por parte: 1,99" in salida
    assert "Sin dato de vehiculos_implicados: 14 partes" in salida


def test_recuento_vacio_no_falla():
    salida = contar_partes(Filtros(distrito="Moncloa", fecha_hasta="2024-01-01"), agrupar_por="mes")
    assert "Partes: 0" in salida


def test_texto_literal_sin_tildes():
    salida = listar_partes(texto_contiene=["FÚGA"], limite=50)
    assert "15 partes cumplen las condiciones" in salida


def test_el_texto_casa_desde_el_principio_de_palabra():
    salida = listar_partes(texto_contiene=["arde", "ardi"], limite=50)
    assert "20240208-0011" in salida and "1 partes cumplen" in salida


@pytest.mark.parametrize(
    ("nombre", "distrito"),
    [("Puente de Vallecas", "VALLECAS"), ("Moncloa-Aravaca", "MONCLOA"), ("tetuán", "TETUAN"),
     ("San Blas-Canillejas", "SAN BLAS"), ("Chamartín", None)],
)  # fmt: skip
def test_nombres_de_distrito(nombre, distrito):
    assert tools._match("distrito", nombre) == distrito


def test_una_carretera_parecida_no_se_confunde():
    assert tools._match("carretera", "M300") is None
    assert tools._match("carretera", "A-42") == "A42"


@pytest.mark.parametrize(
    "filtros",
    [
        Filtros(fecha_desde="2024-13-45"),
        Filtros(fecha_desde="01/02/2024"),
        Filtros(fecha_desde="2024-05-01", fecha_hasta="2024-03-01"),
    ],
)
def test_fechas_imposibles(filtros):
    for herramienta in (contar_partes, listar_partes):
        assert "fecha" in herramienta(filtros) and "Partes:" not in herramienta(filtros)
    assert "No hay partes" not in buscar_descripciones("accidente", filtros=filtros)


def _almacen_falso(puntuados):
    docs = [
        (
            SimpleNamespace(
                id=f"{doc}#p0001#{i:02d}",
                metadata={"doc_id": doc, "pagina": 1, "audiencia": "x"},
                page_content="t",
            ),
            score,
        )
        for i, (doc, score) in enumerate(puntuados)
    ]
    return lambda: SimpleNamespace(similarity_search_with_score=lambda *args, **kwargs: docs)


def test_una_guia_breve_no_queda_tapada(monkeypatch):
    puntuados = [("manual", 0.9), ("manual", 0.89), ("manual", 0.88), ("manual", 0.87), ("guia", 0.6)]
    monkeypatch.setattr(tools, "_almacen", _almacen_falso(puntuados))
    assert "[guia#" in buscar_procedimientos("x", k=3)


def test_si_sobra_sitio_se_completa(monkeypatch):
    puntuados = [("manual", 0.9), ("manual", 0.89), ("manual", 0.88), ("manual", 0.5)]
    monkeypatch.setattr(tools, "_almacen", _almacen_falso(puntuados))
    assert buscar_procedimientos("x", k=6).count("[manual#") == 3


def test_un_fallo_de_pinecone_no_lanza(monkeypatch):
    def caido():
        raise ConnectionError("sin red")

    monkeypatch.setattr(tools, "_almacen", caido)
    assert "No se han podido consultar" in buscar_descripciones("accidente")
    assert "No se han podido consultar" in buscar_procedimientos("hemorragia")
