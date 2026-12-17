"""Descarga, trocea e indexa los procedimientos médicos de la Comunidad de Madrid.

Los PDF se describen en fuentes_procedimientos/fuentes.json y se guardan en
fuentes_procedimientos/pdf (fuera del repositorio). Cada trozo es un vector del
mismo índice de Pinecone que los partes, en el espacio de nombres «procedimientos».

    python procedimientos.py descargar [doc_id]
    python procedimientos.py inspeccionar doc_id
    python procedimientos.py trocear doc_id [--muestra N] [--comprobar]
    python procedimientos.py indexar [doc_id] [--force]
    python procedimientos.py estado
"""

import argparse
import bisect
import hashlib
import json
import re
import time
import unicodedata
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

CARPETA = Path(__file__).resolve().parent / "fuentes_procedimientos"
PDF_DIR = CARPETA / "pdf"
NAMESPACE = "procedimientos"
USER_AGENT = "Mozilla/5.0 (compatible; descarga-documentos/1.0)"
PAUSA_HOST = 10  # segundos entre peticiones al mismo servidor (Crawl-delay de comunidad.madrid)

TAM_TROZO = 1200
SOLAPE = 150
MIN_TROZO = 200
MARGEN = 0.08  # franja superior e inferior de la página donde viven cabeceras y pies
MIN_SUELTO = 100  # por debajo de esto, un grupo de secciones no merece un vector
FACTOR_TITULO = 1.15  # un título es al menos un 15 % mayor que el cuerpo del texto
FACTOR_TITULO_NEGRITA = 1.05  # o algo mayor y además en negrita

REF_RE = re.compile(r"^([a-z0-9-]+)#p(\d{4})#(\d{2,})$")
_GUIA_INDICE = re.compile(r"(\.\s?){4,}\s*\d+\s*$|…{2,}\s*\d+\s*$")
_SOLO_NUMERO = re.compile(r"^[\d\s\-–—|·./]+$")


@lru_cache(maxsize=1)
def cargar_fuentes() -> dict[str, dict]:
    fuentes = json.loads((CARPETA / "fuentes.json").read_text(encoding="utf-8"))
    return {fuente["id"]: fuente for fuente in fuentes}


def ruta_pdf(doc_id: str) -> Path:
    return PDF_DIR / f"{doc_id}.pdf"


def resolver_ref(ref: str) -> dict | None:
    """Convierte el id de un trozo en la cita que se muestra: documento, página y enlace."""
    match = REF_RE.match(ref.strip())
    fuente = cargar_fuentes().get(match.group(1)) if match else None
    if not fuente:
        return None
    pagina = int(match.group(2))
    return {
        "ref": ref.strip(),
        "fuente": fuente["titulo"],
        "organismo": fuente["organismo"],
        "anio": fuente.get("anio"),
        "audiencia": fuente["audiencia"],
        "pagina": pagina,
        "url": f"{fuente['url']}#page={pagina}",
    }


def _seleccion(doc_id: str | None) -> list[dict]:
    fuentes = cargar_fuentes()
    if doc_id is None:
        return list(fuentes.values())
    if doc_id not in fuentes:
        raise SystemExit(f"No existe el documento «{doc_id}». Válidos: {', '.join(fuentes)}.")
    return [fuentes[doc_id]]


# --- Descarga -------------------------------------------------------------


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def descargar(doc_id: str | None = None) -> None:
    PDF_DIR.mkdir(parents=True, exist_ok=True)
    ultima: dict[str, float] = {}
    for fuente in _seleccion(doc_id):
        destino = ruta_pdf(fuente["id"])
        esperado = fuente.get("sha256")
        if destino.exists():
            sha = _sha256(destino)
            if esperado and sha != esperado:
                print(f"{fuente['id']}: el fichero local no coincide con el sha256 de fuentes.json.")
                print("  Bórralo y vuelve a descargar, o actualiza el sha256 si la fuente cambió.")
            else:
                print(f"{fuente['id']}: ya descargado ({destino.stat().st_size / 1e6:.1f} MB).")
            continue

        host = urlsplit(fuente["url"]).netloc
        espera = PAUSA_HOST - (time.monotonic() - ultima.get(host, -PAUSA_HOST))
        if espera > 0:
            time.sleep(espera)
        parcial = destino.with_suffix(".pdf.part")
        digest = hashlib.sha256()
        request = urllib.request.Request(fuente["url"], headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=120) as response, parcial.open("wb") as out:
                declarado = response.headers.get("Content-Length")
                cabecera = b""
                total = 0
                for block in iter(lambda: response.read(1 << 20), b""):
                    if total == 0:
                        cabecera = block[:5]
                    out.write(block)
                    digest.update(block)
                    total += len(block)
        except OSError as error:
            parcial.unlink(missing_ok=True)
            print(f"{fuente['id']}: no se pudo descargar ({error}).")
            continue
        finally:
            ultima[host] = time.monotonic()

        if cabecera != b"%PDF-" or (declarado and int(declarado) != total):
            parcial.unlink(missing_ok=True)
            print(f"{fuente['id']}: la respuesta no es un PDF completo; se descarta.")
            continue
        parcial.rename(destino)
        sha = digest.hexdigest()
        print(f"{fuente['id']}: {total / 1e6:.1f} MB · sha256 {sha}")
        if esperado and sha != esperado:
            print("  Aviso: no coincide con el sha256 de fuentes.json; la fuente ha cambiado.")


# --- Extracción -----------------------------------------------------------

# Entradas del índice del PDF que solo agrupan a otras: no aportan nada a la etiqueta.
RAICES = {"indice", "indicegeneral", "temario", "portada"}
# Partes del documento que no describen cómo actuar y que casan con cualquier búsqueda.
EXCLUIDAS = RAICES | {
    "indicedecapitulo",
    "indicedeautores",
    "bibliografia",
    "referencias",
    "referenciasbibliograficas",
    "autores",
    "paginadecreditos",
    "creditos",
    "prologo",
    "presentacion",
    "gruposdetrabajo",
    "miembrosdelacomision",
    "coordinadorcomision",
    "abreviaturas",
    "acronimos",
    "agradecimientos",
}


@dataclass
class Linea:
    texto: str
    tam: float
    negrita: bool
    arriba: float  # posición vertical relativa del borde superior (0 = arriba)
    abajo: float


@dataclass
class Seccion:
    titulo: str
    ruta: str  # capítulo vigente: índice del PDF y cabecera de la página
    pagina: int
    parrafos: list[tuple[int, str]] = field(default_factory=list)  # (página, texto)

    @property
    def cuerpo(self) -> int:
        return sum(len(texto) for _, texto in self.parrafos)

    @property
    def titulo_propio(self) -> str:
        """El título sin la parte que ya dice la ruta (hay guías que lo repiten de adorno)."""
        ultimo = [_clave(word) for word in self.ruta.split(" › ")[-1].split()]
        ultimo = [key for key in ultimo if key]
        palabras = [(word, _clave(word)) for word in self.titulo.split()]
        palabras = [item for item in palabras if item[1]]
        if not ultimo:
            return self.titulo
        resto, i = [], 0
        while i < len(palabras):
            if [key for _, key in palabras[i : i + len(ultimo)]] == ultimo:
                i += len(ultimo)
            else:
                resto.append(palabras[i][0])
                i += 1
        return " ".join(resto)

    @property
    def etiqueta(self) -> str:
        return " › ".join(parte for parte in (self.ruta, self.titulo_propio) if parte)[:220]


@dataclass
class Extraccion:
    paginas: int
    secciones: list[Seccion]
    cuerpo: float
    tamanos: Counter
    cabeceras: list[str]
    paginas_excluidas: list[int]
    paginas_sin_texto: list[int]
    indice_pdf: list[tuple[int, str, int]]


def _clave(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(ch for ch in plain.lower() if ch.isalnum())


def _clave_titulo(text: str) -> str:
    """Clave de un título sin su numeración: «10.- BIBLIOGRAFÍA» es «bibliografia»."""
    return _clave(re.sub(r"^[\d.\-–\s]+", "", text))


def _limpiar(text: str) -> str:
    text = re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text))
    # Las viñetas de fuentes de símbolos llegan como caracteres de uso privado, sin significado.
    return "".join(ch for ch in text if unicodedata.category(ch) not in ("Co", "Cc", "Cf", "Cn")).strip()


def _unir(lineas: list[str]) -> str:
    """Une las líneas de un párrafo y deshace los cortes de palabra con guion."""
    texto = ""
    for linea in lineas:
        if texto.endswith("-") and linea[:1].islower():
            texto = texto[:-1] + linea
        elif texto:
            texto += " " + linea
        else:
            texto = linea
    return texto


def _rutas_indice(indice: list, paginas: int) -> tuple[list[str], list[bool]]:
    """Para cada página, su ruta en el índice del PDF y si cae en una parte excluida."""
    rutas = [""] * (paginas + 1)
    excluida = [False] * (paginas + 1)
    pila: list[tuple[int, str]] = []
    entradas = sorted(
        (pagina, orden, nivel, titulo) for orden, (nivel, titulo, pagina) in enumerate(indice)
    )
    cursor = 0
    for pagina in range(1, paginas + 1):
        while cursor < len(entradas) and entradas[cursor][0] <= pagina:
            _, _, nivel, titulo = entradas[cursor]
            pila = [item for item in pila if item[0] < nivel]
            pila.append((nivel, _limpiar(titulo)))
            cursor += 1
        utiles = [titulo for _, titulo in pila if _clave_titulo(titulo) not in RAICES]
        rutas[pagina] = " › ".join(utiles[-2:])
        excluida[pagina] = bool(pila) and _clave_titulo(pila[-1][1]) in EXCLUIDAS
    return rutas, excluida


def abrir_pdf(fuente: dict):
    import pymupdf

    ruta = ruta_pdf(fuente["id"])
    if not ruta.exists():
        raise SystemExit(
            f"Falta {ruta.name}. Ejecuta primero: python procedimientos.py descargar {fuente['id']}"
        )
    pdf = pymupdf.open(ruta)
    if pdf.needs_pass and not pdf.authenticate(""):
        raise SystemExit(f"{fuente['id']}: el PDF está cifrado y no se puede leer.")
    return pdf


def extraer(fuente: dict) -> Extraccion:
    """Lee el PDF y lo devuelve como secciones de párrafos, sin cabeceras, pies ni índices."""
    pdf = abrir_pdf(fuente)
    total = pdf.page_count
    indice_pdf = [(nivel, titulo, pagina) for nivel, titulo, pagina, *_ in pdf.get_toc()]
    rutas, excluida = _rutas_indice(indice_pdf, total)

    paginas: list[list[list[Linea]]] = []
    sin_texto: list[int] = []
    tamanos: Counter = Counter()
    for numero, page in enumerate(pdf, start=1):
        alto = page.rect.height or 1
        bloques: list[list[Linea]] = []
        caracteres = 0
        for block in page.get_text("dict")["blocks"]:
            if block.get("type") != 0:
                continue
            lineas = []
            for line in block["lines"]:
                spans = [span for span in line["spans"] if span["text"].strip()]
                texto = _limpiar("".join(span["text"] for span in line["spans"]))
                if not spans or not texto:
                    continue
                principal = max(spans, key=lambda span: len(span["text"]))
                lineas.append(
                    Linea(
                        texto,
                        principal["size"],
                        bool(principal["flags"] & 16),
                        line["bbox"][1] / alto,
                        line["bbox"][3] / alto,
                    )
                )
                tamanos[round(principal["size"] * 2) / 2] += len(texto)
                caracteres += len(texto)
            if lineas:
                bloques.append(lineas)
        if caracteres < 30 and page.get_images():
            sin_texto.append(numero)
        paginas.append(bloques)
    pdf.close()

    cuerpo = tamanos.most_common(1)[0][0] if tamanos else 0.0

    # Cabeceras y pies: la misma línea, en la franja del margen, repetida en muchas páginas.
    def en_margen(linea: Linea) -> bool:
        return linea.arriba < MARGEN or linea.arriba > 1 - MARGEN

    def patron(linea: Linea) -> str:
        return re.sub(r"\d+", "#", linea.texto.lower())

    repeticiones: Counter = Counter()
    for bloques in paginas:
        repeticiones.update(
            {patron(linea) for bloque in bloques for linea in bloque if en_margen(linea)}
        )
    minimo = 3 if total < 30 else 4
    cabeceras = {texto for texto, veces in repeticiones.items() if veces >= minimo}

    def es_ruido(linea: Linea) -> bool:
        if not en_margen(linea):
            return False
        return patron(linea) in cabeceras or bool(_SOLO_NUMERO.match(linea.texto))

    def es_titulo(linea: Linea) -> bool:
        if cuerpo <= 0 or not 4 <= len(linea.texto) <= 120:
            return False
        if not any(ch.isalpha() for ch in linea.texto):
            return False
        factor = FACTOR_TITULO_NEGRITA if linea.negrita else FACTOR_TITULO
        return linea.tam >= cuerpo * factor

    # Si el índice del PDF es pobre, el capítulo se toma de la cabecera de la página:
    # la línea repetida más específica (la que sale en menos páginas).
    usar_cabecera = len(indice_pdf) < total / 20
    clave_documento = _clave(fuente["titulo"])

    def capitulo(bloques: list[list[Linea]]) -> str:
        if not usar_cabecera:
            return ""
        candidatas = []
        for linea in (linea for bloque in bloques for linea in bloque):
            veces = repeticiones[patron(linea)]
            clave = _clave(linea.texto)
            if (
                en_margen(linea)
                and patron(linea) in cabeceras
                and veces <= total / 2
                and len(clave) >= 8
                and clave not in clave_documento
                and clave_documento not in clave
            ):
                candidatas.append((veces, linea.texto))
        return min(candidatas, key=lambda item: item[0])[1] if candidatas else ""

    secciones: list[Seccion] = []
    actual: Seccion | None = None
    paginas_excluidas: list[int] = []
    ruta_previa = None
    for numero, bloques in enumerate(paginas, start=1):
        cabecera = capitulo(bloques)
        ruta = rutas[numero]
        if cabecera and _clave(cabecera) not in _clave(ruta):
            ruta = " › ".join(parte for parte in (ruta, cabecera) if parte)
        bloques = [[linea for linea in bloque if not es_ruido(linea)] for bloque in bloques]
        lineas = [linea for bloque in bloques for linea in bloque]
        guias = sum(bool(_GUIA_INDICE.search(linea.texto)) for linea in lineas)
        if excluida[numero] or (len(lineas) >= 5 and guias / len(lineas) >= 0.4):
            paginas_excluidas.append(numero)
            actual = None
            ruta_previa = None
            continue

        # Un cambio de capítulo abre sección aunque no haya título visible.
        if ruta != ruta_previa:
            actual = None
            ruta_previa = ruta
        for bloque in bloques:
            tramo: list[str] = []
            titulo: list[str] = []

            def cerrar_tramo() -> None:
                nonlocal actual
                if not tramo:
                    return
                if actual is None:
                    actual = Seccion("", ruta, numero)
                    secciones.append(actual)
                actual.parrafos.append((numero, _unir(tramo)))
                tramo.clear()

            def cerrar_titulo() -> None:
                nonlocal actual
                if not titulo:
                    return
                texto = _unir(titulo)
                # Un título partido en varios bloques sigue siendo un solo título.
                if actual is not None and not actual.parrafos and actual.titulo:
                    actual.titulo = f"{actual.titulo} {texto}"[:160]
                else:
                    actual = Seccion(texto[:160], ruta, numero)
                    secciones.append(actual)
                titulo.clear()

            for linea in bloque:
                if es_titulo(linea):
                    cerrar_tramo()
                    titulo.append(linea.texto)
                else:
                    cerrar_titulo()
                    tramo.append(linea.texto)
            cerrar_titulo()
            cerrar_tramo()

    secciones = [
        seccion for seccion in secciones if _clave_titulo(seccion.titulo) not in EXCLUIDAS
    ]
    return Extraccion(
        paginas=total,
        secciones=secciones,
        cuerpo=cuerpo,
        tamanos=tamanos,
        cabeceras=sorted(cabeceras),
        paginas_excluidas=paginas_excluidas,
        paginas_sin_texto=sin_texto,
        indice_pdf=indice_pdf,
    )


# --- Troceado -------------------------------------------------------------


def trocear(fuente: dict, extraccion: Extraccion | None = None) -> list:
    """Parte cada sección en trozos con solape y anota la página donde empieza cada uno."""
    from langchain_core.documents import Document
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    extraccion = extraccion or extraer(fuente)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=TAM_TROZO,
        chunk_overlap=SOLAPE,
        add_start_index=True,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    anio = fuente.get("anio")
    cabecera = f"{fuente['titulo']} ({anio})" if anio else fuente["titulo"]
    base = {"doc_id": fuente["id"], "titulo": fuente["titulo"], "audiencia": fuente["audiencia"]}
    if anio:
        base["anio"] = int(anio)

    docs: list[Document] = []
    por_pagina: Counter = Counter()

    def emitir(etiqueta: str, parrafos: list[tuple[int, str]]) -> None:
        inicios, numeros, posicion = [], [], 0
        for pagina, texto in parrafos:
            inicios.append(posicion)
            numeros.append(pagina)
            posicion += len(texto) + 2
        completo = "\n\n".join(texto for _, texto in parrafos)

        def pagina_de(offset: int) -> int:
            return numeros[max(0, bisect.bisect_right(inicios, offset) - 1)]

        tramos: list[tuple[int, int]] = []  # (inicio, fin) sobre el texto de la sección
        for piece in splitter.create_documents([completo]):
            inicio = piece.metadata.get("start_index", -1)
            if inicio < 0:
                inicio = tramos[-1][1] if tramos else 0
            fin = inicio + len(piece.page_content)
            # Un resto corto al final de la sección se une al trozo anterior.
            if tramos and fin - inicio < MIN_TROZO:
                tramos[-1] = (tramos[-1][0], fin)
            else:
                tramos.append((inicio, fin))

        for inicio, fin in tramos:
            pagina = pagina_de(inicio)
            numero = por_pagina[pagina]
            por_pagina[pagina] += 1
            metadata = {**base, "pagina": pagina, "pagina_fin": pagina_de(fin - 1)}
            if etiqueta:
                metadata["seccion"] = etiqueta
            encabezado = f"{cabecera} — {etiqueta}" if etiqueta else cabecera
            docs.append(
                Document(
                    id=f"{fuente['id']}#p{pagina:04d}#{numero:02d}",
                    page_content=f"{encabezado}\n{completo[inicio:fin].strip()}",
                    metadata=metadata,
                )
            )

    # Las secciones cortas del mismo capítulo se juntan hasta llenar un trozo: en las guías
    # breves, «cómo reconocerlo» y «qué hacer» quedan así en el mismo vector.
    grupo: list[Seccion] = []

    def vaciar() -> None:
        if sum(seccion.cuerpo for seccion in grupo) >= MIN_SUELTO:
            if len(grupo) == 1:
                emitir(grupo[0].etiqueta, grupo[0].parrafos)
            else:
                parrafos: list[tuple[int, str]] = []
                for seccion in grupo:
                    if seccion.titulo_propio:
                        parrafos.append((seccion.pagina, seccion.titulo_propio))
                    parrafos.extend(seccion.parrafos)
                etiqueta = grupo[0].ruta or next(
                    (seccion.titulo for seccion in grupo if seccion.titulo), ""
                )
                emitir(etiqueta, parrafos)
        grupo.clear()

    for seccion in extraccion.secciones:
        lleno = sum(item.cuerpo for item in grupo) + seccion.cuerpo > TAM_TROZO
        if grupo and (seccion.ruta != grupo[0].ruta or lleno):
            vaciar()
        grupo.append(seccion)
    vaciar()
    return docs


# --- Índice ---------------------------------------------------------------


def _ids_existentes(index, doc_id: str) -> set[str]:
    ids: set[str] = set()
    for page in index.list(prefix=f"{doc_id}#", namespace=NAMESPACE):
        ids.update(page)
    return ids


def indexar(doc_id: str | None = None, force: bool = False) -> None:
    from langchain_pinecone import PineconeVectorStore

    from embeddings import INDEX_NAME, ensure_index, get_embeddings

    index = ensure_index()
    store = PineconeVectorStore(index=index, embedding=get_embeddings(progreso=True))
    for fuente in _seleccion(doc_id):
        docs = trocear(fuente)
        if not docs:
            print(f"{fuente['id']}: no se ha extraído texto; no se indexa.")
            continue
        existentes = _ids_existentes(index, fuente["id"])
        # Sin --force solo se sube lo que falta: una indexación interrumpida se reanuda.
        pendientes = docs if force else [doc for doc in docs if doc.id not in existentes]
        sobrantes = sorted(existentes - {doc.id for doc in docs})
        if not pendientes and not sobrantes:
            print(f"{fuente['id']}: ya tiene sus {len(docs)} trozos. Usa --force para rehacerlo.")
            continue
        if pendientes:
            store.add_documents(
                pendientes,
                ids=[doc.id for doc in pendientes],
                namespace=NAMESPACE,
                embedding_chunk_size=100,
                batch_size=100,
                async_req=False,
            )
        # Los trozos que ya no existen tras cambiar el troceado se borran.
        for start in range(0, len(sobrantes), 500):
            index.delete(ids=sobrantes[start : start + 500], namespace=NAMESPACE)
        print(
            f"{fuente['id']}: {len(pendientes)} trozos subidos, {len(sobrantes)} borrados; "
            f"{len(docs)} en {INDEX_NAME}/{NAMESPACE}."
        )


def estado() -> None:
    from embeddings import INDEX_NAME, pinecone_client

    index = pinecone_client().Index(INDEX_NAME)
    stats = index.describe_index_stats()
    print(f"Índice {INDEX_NAME}:")
    for nombre, resumen in (stats.namespaces or {}).items():
        print(f"  espacio «{nombre or '(por defecto)'}»: {resumen.vector_count} vectores")
    for fuente in cargar_fuentes().values():
        print(f"  {fuente['id']}: {len(_ids_existentes(index, fuente['id']))} trozos")


# --- Revisión sin claves --------------------------------------------------


def inspeccionar(doc_id: str) -> None:
    """Muestra lo que ve el extractor, para ajustar la detección de títulos y cabeceras."""
    (fuente,) = _seleccion(doc_id)
    datos = extraer(fuente)
    print(f"{fuente['titulo']}: {datos.paginas} páginas")
    print(f"Índice del PDF: {len(datos.indice_pdf)} entradas")
    for nivel, titulo, pagina in datos.indice_pdf[:15]:
        print(f"  {'  ' * (nivel - 1)}{_limpiar(titulo)} (pág. {pagina})")
    print(f"Tamaño del cuerpo: {datos.cuerpo}")
    for tam, caracteres in datos.tamanos.most_common(8):
        print(f"  {tam:>5}: {caracteres} caracteres")
    print(f"Cabeceras y pies descartados: {len(datos.cabeceras)}")
    for texto in datos.cabeceras[:12]:
        print(f"  {texto[:100]}")
    print(f"Páginas descartadas (índices, autores, bibliografía…): {len(datos.paginas_excluidas)}")
    print(f"Páginas sin texto (solo imagen): {len(datos.paginas_sin_texto)}")
    if len(datos.paginas_sin_texto) > 0.2 * datos.paginas:
        print("  Aviso: más del 20 % del documento no tiene texto; haría falta OCR.")
    print(f"Secciones: {len(datos.secciones)}")
    paso = max(1, len(datos.secciones) // 40)
    for seccion in datos.secciones[::paso]:
        print(f"  pág. {seccion.pagina:>4} · {seccion.cuerpo:>6} car. · {seccion.etiqueta[:110]}")


def revisar_trozos(doc_id: str, muestra: int = 0, comprobar: bool = False) -> None:
    (fuente,) = _seleccion(doc_id)
    datos = extraer(fuente)
    docs = trocear(fuente, datos)
    largos = sorted(len(doc.page_content) for doc in docs)
    print(f"{fuente['id']}: {len(docs)} trozos de {datos.paginas} páginas")
    if largos:
        print(f"  longitud mín/mediana/máx: {largos[0]}/{largos[len(largos) // 2]}/{largos[-1]}")
    paso = max(1, len(docs) // muestra) if muestra else 0
    for doc in docs[::paso][:muestra] if muestra else []:
        print(f"\n--- {doc.id} · págs. {doc.metadata['pagina']}-{doc.metadata['pagina_fin']}")
        print(doc.page_content)
    if not comprobar:
        return
    ids = [doc.id for doc in docs]
    assert len(ids) == len(set(ids)), "hay ids repetidos"
    assert all(REF_RE.match(doc_id) for doc_id in ids), "hay ids con formato incorrecto"
    assert all(
        1 <= doc.metadata["pagina"] <= doc.metadata["pagina_fin"] <= datos.paginas for doc in docs
    ), "hay páginas fuera de rango"
    limite = TAM_TROZO + MIN_TROZO + 320  # trozo, resto unido y encabezado
    assert largos[-1] <= limite, f"hay un trozo de {largos[-1]} caracteres"
    cubiertas = set()
    for doc in docs:
        cubiertas.update(range(doc.metadata["pagina"], doc.metadata["pagina_fin"] + 1))
    # Se compara con las páginas que el extractor conserva: índices, autores y
    # bibliografía se descartan a propósito y no cuentan como texto perdido.
    con_texto = {pagina for seccion in datos.secciones for pagina, _ in seccion.parrafos}
    cobertura = len(cubiertas & con_texto) / max(1, len(con_texto))
    print(f"  páginas indexadas: {len(cubiertas)} de {datos.paginas}")
    print(f"  cobertura del texto extraído: {cobertura:.1%}")
    assert cobertura >= 0.95, "se pierde demasiado texto al trocear"
    print("  comprobaciones correctas")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="orden", required=True)
    sub.add_parser("descargar").add_argument("doc_id", nargs="?")
    sub.add_parser("inspeccionar").add_argument("doc_id")
    p_trocear = sub.add_parser("trocear")
    p_trocear.add_argument("doc_id")
    p_trocear.add_argument("--muestra", type=int, default=0)
    p_trocear.add_argument("--comprobar", action="store_true")
    p_indexar = sub.add_parser("indexar")
    p_indexar.add_argument("doc_id", nargs="?")
    p_indexar.add_argument("--force", action="store_true")
    sub.add_parser("estado")
    args = parser.parse_args()

    if args.orden == "descargar":
        descargar(args.doc_id)
    elif args.orden == "inspeccionar":
        inspeccionar(args.doc_id)
    elif args.orden == "trocear":
        revisar_trozos(args.doc_id, args.muestra, args.comprobar)
    elif args.orden == "indexar":
        indexar(args.doc_id, args.force)
    else:
        estado()
