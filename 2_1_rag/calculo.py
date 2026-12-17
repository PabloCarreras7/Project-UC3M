"""Calculadora del agente: opera con datos recuperados y deja constancia de su origen.

El modelo escribe la expresión y los datos; la cuenta la hace este módulo. Si la fórmula
viene de un procedimiento, cada constante tiene que aparecer en el pasaje citado, de modo
que una dosis recordada de memoria no pasa por una dosis del manual.
"""

import ast
import hashlib
import json
import math
import operator

from numeros import consta, formato, valores

# Conversiones que no dependen de la fuente: porcentajes, minutos, miligramos a gramos.
NEUTRAS = {0.0, 1.0, 60.0, 100.0, 1000.0}
MAX_EXPRESION = 200
MAX_EXPONENTE = 6
_OPERACIONES = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}
_FUNCIONES = {"min": min, "max": max, "round": round, "sqrt": math.sqrt, "abs": abs}


class ErrorCalculo(ValueError):
    """La cuenta no se puede hacer; el mensaje explica al agente cómo corregirla."""


def _es_numero(valor: object) -> bool:
    return isinstance(valor, (int, float)) and not isinstance(valor, bool)


def _evaluar(nodo: ast.AST, variables: dict[str, float]) -> float:
    if isinstance(nodo, ast.Expression):
        return _evaluar(nodo.body, variables)
    if isinstance(nodo, ast.Constant) and _es_numero(nodo.value):
        return nodo.value
    if isinstance(nodo, ast.Name):
        if nodo.id not in variables:
            raise ErrorCalculo(f"Falta el valor de «{nodo.id}» en variables.")
        return variables[nodo.id]
    if isinstance(nodo, ast.UnaryOp) and isinstance(nodo.op, (ast.USub, ast.UAdd)):
        valor = _evaluar(nodo.operand, variables)
        return -valor if isinstance(nodo.op, ast.USub) else valor
    if isinstance(nodo, ast.BinOp) and type(nodo.op) in _OPERACIONES:
        izquierda, derecha = _evaluar(nodo.left, variables), _evaluar(nodo.right, variables)
        if isinstance(nodo.op, ast.Pow) and abs(derecha) > MAX_EXPONENTE:
            raise ErrorCalculo(f"El exponente no puede pasar de {MAX_EXPONENTE}.")
        return _OPERACIONES[type(nodo.op)](izquierda, derecha)
    if (
        isinstance(nodo, ast.Call)
        and isinstance(nodo.func, ast.Name)
        and nodo.func.id in _FUNCIONES
        and not nodo.keywords
    ):
        argumentos = [_evaluar(arg, variables) for arg in nodo.args]
        if nodo.func.id == "round" and len(argumentos) == 2:
            argumentos[1] = int(argumentos[1])
        return _FUNCIONES[nodo.func.id](*argumentos)
    raise ErrorCalculo(
        "La expresión solo admite números, variables, + - * / **, paréntesis y "
        f"{', '.join(_FUNCIONES)}."
    )


def calcular_expresion(
    concepto: str,
    expresion: str,
    variables: dict[str, float],
    unidad: str = "",
    ref: str | None = None,
    pasaje: str = "",
    conocidos: set[float] | None = None,
) -> dict:
    """Hace la cuenta y devuelve el registro que se enseña. Lanza ErrorCalculo si no es válida.

    pasaje es el texto del procedimiento citado en ref; conocidos, los números que han
    aparecido en la pregunta y en los resultados de las herramientas.
    """
    expresion = expresion.strip().replace("×", "*").replace("÷", "/").replace("^", "**")
    if not expresion or len(expresion) > MAX_EXPRESION:
        raise ErrorCalculo(f"La expresión debe tener entre 1 y {MAX_EXPRESION} caracteres.")
    try:
        arbol = ast.parse(expresion, mode="eval")
    except (SyntaxError, ValueError):
        raise ErrorCalculo(
            f"No se entiende la expresión «{expresion}». Usa punto decimal y * para multiplicar."
        ) from None

    nombres = {nodo.id for nodo in ast.walk(arbol) if isinstance(nodo, ast.Name)} - set(_FUNCIONES)
    usadas = {nombre: valor for nombre, valor in variables.items() if nombre in nombres}
    # Los decimales de round(x, 2) son formato, no un dato.
    decimales = {
        id(nodo.args[1])
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Call) and getattr(nodo.func, "id", "") == "round" and len(nodo.args) > 1
    }
    constantes = {
        float(nodo.value)
        for nodo in ast.walk(arbol)
        if isinstance(nodo, ast.Constant) and _es_numero(nodo.value) and id(nodo) not in decimales
    }
    # Con fórmula citada, hasta la mitad tiene que constar: el 2 podría ser una dosis.
    admitidas = NEUTRAS | (valores(pasaje) if ref else {2.0})
    ajenas = sorted(valor for valor in constantes if not consta(valor, admitidas))
    if ajenas:
        lista = ", ".join(formato(valor) for valor in ajenas)
        if ref:
            raise ErrorCalculo(
                f"El pasaje {ref} no contiene: {lista}. Usa solo las constantes de la fórmula del "
                "pasaje y pasa los datos del caso en variables."
            )
        raise ErrorCalculo(
            f"Pasa en variables los datos que operas ({lista}), o cita en ref el pasaje del que "
            "sale la fórmula."
        )

    try:
        resultado = float(_evaluar(arbol, usadas))
    except ErrorCalculo:
        raise
    except ZeroDivisionError:
        raise ErrorCalculo("División por cero: no hay datos para esa proporción.") from None
    except (ValueError, TypeError, OverflowError) as error:
        raise ErrorCalculo(f"La cuenta no se puede hacer: {error}.") from None
    if not math.isfinite(resultado):
        raise ErrorCalculo("El resultado no es un número finito.")

    firma = json.dumps([expresion, sorted(usadas.items()), unidad, ref], ensure_ascii=False)
    return {
        "id": f"calc-{hashlib.sha256(firma.encode()).hexdigest()[:8]}",
        "concepto": concepto.strip(),
        "expresion": expresion,
        "variables": usadas,
        "resultado": resultado,
        "texto": f"{formato(resultado)} {unidad}".strip(),
        "unidad": unidad,
        "ref": ref,
        "sin_origen": sorted(
            nombre
            for nombre, valor in usadas.items()
            if conocidos is not None and not consta(valor, conocidos)
        ),
    }


def describir(calculo: dict) -> str:
    """Lo que lee el agente: identificador, cuenta y resultado."""
    datos = ", ".join(f"{nombre} = {formato(valor)}" for nombre, valor in calculo["variables"].items())
    lineas = [
        f"[{calculo['id']}] {calculo['concepto']}: {calculo['texto']}",
        f"Cuenta: {calculo['expresion']}" + (f" con {datos}" if datos else ""),
    ]
    if calculo["ref"]:
        lineas.append(f"Fórmula: {calculo['ref']}")
    if calculo["sin_origen"]:
        lineas.append(
            "Aviso: no consta en la pregunta ni en las búsquedas el valor de "
            f"{', '.join(calculo['sin_origen'])}. Si es una suposición, dilo en la nota."
        )
    return "\n".join(lineas)
