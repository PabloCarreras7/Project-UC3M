import pytest

from calculo import ErrorCalculo, calcular_expresion, describir
from numeros import formato, sin_respaldo, valores

PARKLAND = (
    "Para adultos: volumen a infundir en 24 horas = 4ml cristaloides x Kg de peso x % SCQ1 "
    "(la mitad en las primeras 8 horas y el resto en las 16 horas restantes), diuresis de 0,5-1 ml"
)
REF = "summa-enfermeria#p0601#01"


def calcular(expresion, variables=None, **extra):
    return calcular_expresion("prueba", expresion, variables or {}, **extra)


def test_parkland():
    datos = {"peso": 70, "scq": 20}
    calculo = calcular("4 * peso * scq", datos, unidad="ml", ref=REF, pasaje=PARKLAND)
    assert calculo["resultado"] == 5600
    assert calculo["texto"] == "5.600 ml"
    assert REF in describir(calculo)


def test_la_mitad_del_pasaje_vale_como_constante():
    assert calcular("total / 2 / 8", {"total": 5600}, ref=REF, pasaje=PARKLAND)["resultado"] == 350


def test_rechaza_una_constante_que_no_esta_en_el_pasaje():
    with pytest.raises(ErrorCalculo, match="no contiene: 3"):
        calcular("3 * peso * scq", {"peso": 20, "scq": 15}, ref=REF, pasaje=PARKLAND)


def test_el_dos_no_se_regala_si_se_cita_una_formula():
    with pytest.raises(ErrorCalculo, match="no contiene: 2"):
        calcular("2 * peso", {"peso": 70}, ref=REF, pasaje="Administrar 4 ml por kg")


def test_sin_pasaje_los_datos_van_en_variables():
    with pytest.raises(ErrorCalculo, match="variables"):
        calcular("100 * 39 / 1625")
    assert calcular("round(100 * graves / total, 2)", {"graves": 39, "total": 1625})["resultado"] == 2.4


def test_avisa_de_un_dato_sin_origen():
    calculo = calcular("4 * peso", {"peso": 80}, ref=REF, pasaje=PARKLAND, conocidos={70.0})
    assert calculo["sin_origen"] == ["peso"]


@pytest.mark.parametrize(
    "expresion",
    [
        "__import__('os').system('ls')",
        "peso.__class__",
        "(lambda: 1)()",
        "[1][0]",
        "peso ** 100",
        "peso / 0",
        "sqrt(0 - peso)",
        "altura * peso",
        "4 * ",
        "1 if peso else 0",
        "True + peso",
        "",
        "peso + " * 80 + "peso",
    ],
)
def test_expresiones_no_admitidas(expresion):
    with pytest.raises(ErrorCalculo):
        calcular(expresion, {"peso": 70})


def test_el_identificador_depende_de_la_cuenta():
    uno, otro = calcular("a / b", {"a": 1, "b": 2}), calcular("a / b", {"a": 1, "b": 4})
    assert uno["id"] != otro["id"]
    assert uno["id"] == calcular("a / b", {"a": 1, "b": 2})["id"]


@pytest.mark.parametrize(
    ("texto", "valor"),
    [("5.600 ml", 5600), ("5600", 5600), ("0,9", 0.9), ("0 ́5 ml/Kg", 0.5), ("1.234,5", 1234.5),
     ("la mitad", 2), ("veinte por ciento", 20), ("4ml", 4)],
)  # fmt: skip
def test_lee_numeros_en_espanol(texto, valor):
    assert valor in valores(texto)


def test_sin_respaldo_admite_redondeos():
    conocidos = {1625.0, 86.6667}
    assert sin_respaldo("1.625 partes, el 86,67 %, casi el 87 %", conocidos) == []
    assert sin_respaldo("el 85,2 %", conocidos) == ["85,2"]


@pytest.mark.parametrize(
    ("valor", "texto"), [(5600, "5.600"), (2.6462, "2,65"), (0.0123, "0,0123"), (0, "0"), (350.0, "350")]
)
def test_formato(valor, texto):
    assert formato(valor) == texto
