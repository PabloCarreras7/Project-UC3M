"""Lectura de cifras en texto español, para comprobar de dónde sale cada número."""

import re

# 5.600 · 5 600 · 0,9 · 0.9 · y «0 ́5», que es como algunos PDF escriben el 0,5.
_NUMERO = re.compile(r"\d+(?:(?:[.,]|\s?[´́'’]\s?)\d+)*")
_MILES = re.compile(r"\d{1,3}(?:[.,]\d{3})+")
_PALABRAS = {
    "un": 1, "una": 1, "uno": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6,
    "siete": 7, "ocho": 8, "nueve": 9, "diez": 10, "once": 11, "doce": 12, "quince": 15,
    "veinte": 20, "treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60,
    "setenta": 70, "ochenta": 80, "noventa": 90, "cien": 100, "mitad": 2, "doble": 2,
    "tercio": 3, "triple": 3,
}  # fmt: skip


def _lecturas(escrito: str) -> list[tuple[float, int]]:
    """Valores posibles de un número escrito y sus decimales. «5.600» puede ser 5600 o 5,6."""
    limpio = re.sub(r"\s?[´́'’]\s?", ",", escrito)
    lecturas = []
    if _MILES.fullmatch(limpio):
        lecturas.append((float(re.sub(r"[.,]", "", limpio)), 0))
    separadores = re.findall(r"[.,]", limpio)
    if len(separadores) <= 1:
        normal = limpio.replace(",", ".")
        lecturas.append((float(normal), len(normal.partition(".")[2])))
    elif len(set(separadores)) == 2:  # 1.234,5
        entero, _, decimal = limpio.rpartition(separadores[-1])
        lecturas.append((float(f"{re.sub(r'[.,]', '', entero)}.{decimal}"), len(decimal)))
    elif not lecturas:  # 12.5.2024 o una numeración: cada parte por separado
        lecturas.extend((float(parte), 0) for parte in re.split(r"[.,]", limpio))
    return lecturas


def valores(texto: str) -> set[float]:
    """Todos los valores que aparecen en el texto, en cifra o en palabra."""
    encontrados = {valor for match in _NUMERO.findall(texto) for valor, _ in _lecturas(match)}
    palabras = set(re.findall(r"[a-záéíóú]+", texto.lower()))
    encontrados.update(float(valor) for palabra, valor in _PALABRAS.items() if palabra in palabras)
    return encontrados


def consta(valor: float, conocidos: set[float]) -> bool:
    return any(abs(valor - conocido) <= 1e-9 * max(1.0, abs(valor)) for conocido in conocidos)


def sin_respaldo(texto: str, conocidos: set[float]) -> list[str]:
    """Números del texto que no están entre los conocidos, ni siquiera redondeados."""
    faltan = []
    for escrito in dict.fromkeys(_NUMERO.findall(texto)):
        respaldado = any(
            abs(valor - conocido) <= 0.5 * 10**-decimales + 1e-9
            if decimales
            else abs(valor - conocido) < 1e-9 or (valor >= 10 and round(conocido) == valor)
            for valor, decimales in _lecturas(escrito)
            for conocido in conocidos
        )
        if not respaldado:
            faltan.append(escrito)
    return faltan


def leer_cifra(celda: str) -> tuple[float, str] | None:
    """Valor y unidad de una celda que solo tiene una cifra: «13,33 %» → (13.33, "%")."""
    partes = re.fullmatch(r"\s*(-?)(\d[\d.,]*)\s*(\D{0,12})", celda)
    if not partes:
        return None
    texto = partes[2].rstrip(".,")
    # En español el punto es de millar y la coma, decimal; «2.5» solo puede ser 2,5.
    if not re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?|\d+([.,]\d+)?", texto):
        return None
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", texto):
        texto = texto.replace(".", "")
    valor = float(texto.replace(",", "."))
    return (-valor if partes[1] else valor), partes[3].strip()


def formato(valor: float) -> str:
    """Número con coma decimal y punto de millar: 5600 → «5.600», 2.6462 → «2,65»."""
    if abs(valor) >= 100 or float(valor).is_integer():
        redondo = round(valor, 1)
    else:
        redondo = round(valor, 2) if abs(valor) >= 0.1 else float(f"{valor:.3g}")
    texto = f"{redondo:,.10f}".rstrip("0").rstrip(".")
    return texto.replace(",", "\0").replace(".", ",").replace("\0", ".")
