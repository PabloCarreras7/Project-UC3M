"""Páginas de los procedimientos y lugar exacto de cada cita.

Dibuja las páginas con PDFium (pypdfium2, licencia BSD/Apache), no con PyMuPDF (AGPL), que solo
se usa al indexar. Sin los PDF descargados la respuesta funciona igual, sin el fragmento.
"""

import io
import logging
import re
import threading
import unicodedata
from functools import lru_cache

import pypdfium2 as pdfium
import pypdfium2.raw as raw

from procedimientos import REF_RE, cargar_fuentes, ruta_pdf

logger = logging.getLogger(__name__)
ANCHO_MAX = 2000
MIN_CITA = 12  # letras y cifras: menos no identifica un lugar de la página
PAGINAS_PASAJE = 3  # un trozo puede acabar una o dos páginas después de donde empieza
_pdfium = threading.RLock()  # PDFium no admite varios hilos a la vez
_VACIAS = set("para como este esta estos estas cuando donde desde hasta sobre entre tiene deben".split())


def _letras(texto: str) -> tuple[str, list[int]]:
    """Letras y cifras sin tildes ni espacios, y de qué carácter viene cada una.

    Así no estorban los saltos de línea, los guiones de corte ni las ligaduras del PDF.
    """
    salida, origen = [], []
    for i, caracter in enumerate(texto):
        for letra in unicodedata.normalize("NFKD", caracter).lower():
            if letra.isalnum():
                salida.append(letra)
                origen.append(i)
    return "".join(salida), origen


@lru_cache(maxsize=None)
def _documento(doc_id: str):
    return pdfium.PdfDocument(ruta_pdf(doc_id))


def paginas(doc_id: str) -> int:
    """Páginas del documento; 0 si no existe o no se ha descargado."""
    if doc_id not in cargar_fuentes() or not ruta_pdf(doc_id).exists():
        return 0
    with _pdfium:
        return len(_documento(doc_id))


@lru_cache(maxsize=96)
def imagen(doc_id: str, pagina: int, ancho: int) -> bytes:
    with _pdfium:
        hoja = _documento(doc_id)[pagina - 1]
        figura = hoja.render(scale=min(ancho, ANCHO_MAX) / hoja.get_width()).to_pil()
    salida = io.BytesIO()
    figura.convert("RGB").save(salida, "PNG")
    return salida.getvalue()


@lru_cache(maxsize=96)
def _texto_pagina(doc_id: str, pagina: int) -> tuple[str, list[int]]:
    with _pdfium:
        texto = _documento(doc_id)[pagina - 1].get_textpage()
        codigos = [raw.FPDFText_GetUnicode(texto, i) for i in range(texto.count_chars())]
    return _letras("".join(chr(codigo) if codigo else " " for codigo in codigos))


def _rectangulos(doc_id: str, pagina: int, caracteres: list[int]) -> list[list[float]]:
    """Una caja por línea, en fracciones de la página y con el origen arriba a la izquierda."""
    lado = 100_000
    lineas: list[list[float]] = []
    with _pdfium:
        hoja = _documento(doc_id)[pagina - 1]
        texto = hoja.get_textpage()
        for i in caracteres:
            izquierda, abajo, derecha, arriba = texto.get_charbox(i, loose=True)
            # PageToDevice tiene en cuenta el giro y el recorte de la página.
            esquinas = []
            for x, y in ((izquierda, arriba), (derecha, abajo)):
                cx, cy = raw.c_int(), raw.c_int()
                raw.FPDF_PageToDevice(hoja, 0, 0, lado, lado, 0, x, y, cx, cy)
                esquinas.append((cx.value / lado, cy.value / lado))
            (x0, y0), (x1, y1) = esquinas
            x0, x1, y0, y1 = min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1)
            if x1 <= x0 or y1 <= y0:
                continue
            ultima = lineas[-1] if lineas else None
            if ultima and ultima[1] <= (y0 + y1) / 2 <= ultima[3] and x0 >= ultima[0] - 0.01:
                lineas[-1] = [min(ultima[0], x0), min(ultima[1], y0), max(ultima[2], x1), max(ultima[3], y1)]
            else:
                lineas.append([x0, y0, x1, y1])
    return [[round(valor, 4) for valor in linea] for linea in lineas]


def _buscar(doc_id: str, primera: int, total: int, fragmento: str) -> dict | None:
    buscado, _ = _letras(fragmento)
    if len(buscado) < MIN_CITA:
        return None
    for pagina in range(primera, min(total, primera + PAGINAS_PASAJE - 1) + 1):
        letras, origen = _texto_pagina(doc_id, pagina)
        inicio = letras.find(buscado)
        if inicio >= 0:
            caracteres = list(dict.fromkeys(origen[inicio : inicio + len(buscado)]))
            return {"pagina": pagina, "rects": _rectangulos(doc_id, pagina, caracteres)}
    return None


def _mas_parecida(paso: str, pasaje: str) -> str:
    """Frase del pasaje que comparte más palabras con el paso, si comparte bastantes."""

    def claves(texto: str) -> set[str]:
        plano = unicodedata.normalize("NFKD", texto.lower()).encode("ascii", "ignore").decode()
        return {p[:6] for p in re.findall(r"[a-z]{4,}|\d+", plano) if p not in _VACIAS}

    buscadas = claves(paso)
    frases = [frase.strip() for frase in re.split(r"(?<=[.:;])\s+|\n", pasaje) if len(frase.strip()) >= 25]
    if not frases or not buscadas:
        return ""
    puntos, mejor = max(
        (len(comunes := buscadas & claves(frase)) / (len(claves(frase)) + 4) ** 0.5 * bool(comunes), frase)
        for frase in frases
    )
    return mejor if puntos > 0 and len(buscadas & claves(mejor)) >= 2 else ""


def localizar(ref: str, pasaje: str, paso: str, cita: str = "") -> dict | None:
    """Página y cajas de la cita de un paso.

    `literal` es True si el agente copió el fragmento tal cual del pasaje recuperado. Si no, se
    señala la frase del pasaje más parecida al paso, y la interfaz lo dice.
    """
    partes = REF_RE.match(ref)
    total = paginas(partes[1]) if partes else 0
    if not total:
        return None
    doc_id, primera = partes[1], int(partes[2])
    letras_pasaje, _ = _letras(pasaje)
    trozos = [trozo.strip() for trozo in re.split(r"\[?(?:\.\.\.|…)\]?", cita) if trozo.strip()]
    literal = bool(trozos) and all(_letras(trozo)[0] in letras_pasaje for trozo in trozos)
    try:
        marcas = [_buscar(doc_id, primera, total, trozo) for trozo in trozos] if literal else []
        marcas = [marca for marca in marcas if marca]
        texto = cita.strip()
        if not marcas:
            literal, texto = False, _mas_parecida(paso, pasaje)
            marcas = [marca] if texto and (marca := _buscar(doc_id, primera, total, texto)) else []
    except Exception:
        logger.exception("No se pudo localizar la cita de %s", ref)
        return None
    if not marcas:
        texto = ""
    return {"doc": doc_id, "paginas": total, "literal": literal, "texto": texto, "marcas": marcas}
