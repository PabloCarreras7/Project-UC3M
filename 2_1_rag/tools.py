"""Herramientas del agente.

- buscar_descripciones: partes parecidos a la pregunta (Pinecone).
- contar_partes y listar_partes: recuento y listado exactos sobre accidentes_clean.csv con
  pandas, porque un total solo es fiable sobre todas las filas.
- buscar_procedimientos: pasajes que dicen cómo actuar (Pinecone).
- calcular: cuentas con los datos que devuelven las anteriores.

leer_pasaje solo la usa el juez (juez.py).
"""

import os
import re
import threading
import unicodedata
from datetime import date
from functools import lru_cache
from typing import Literal

import pandas as pd
from langchain.tools import ToolRuntime
from langchain_core.tools import tool
from pydantic import BaseModel, Field

from calculo import ErrorCalculo, calcular_expresion, describir
from embeddings import SIN_DESCRIPCION, get_vector_store, load_rows, row_metadata, row_summary
from numeros import formato, valores
from procedimientos import NAMESPACE, cargar_fuentes, resolver_ref

# El agente lanza varias búsquedas a la vez, cada una en un hilo, y todas comparten el
# mismo modelo de embeddings. Por precaución pasan de una en una: codificar es rápido.
_busqueda = threading.Lock()


@lru_cache(maxsize=1)
def _almacen():
    """Conexión con Pinecone, al primer uso: contar, listar y calcular no la necesitan."""
    return get_vector_store()


MAX_K = 20
MAX_LISTA = 50
# Procedimientos: se piden muchos candidatos y se filtran por parecido y por documento.
MAX_K_PROCEDIMIENTOS = 8
CANDIDATOS = 30
MAX_POR_DOCUMENTO = 2
# 0,57 separa las consultas de prueba: las clínicas dan 0,61 o más y las ajenas, 0,54 o menos.
UMBRAL = float(os.environ.get("PROCEDIMIENTOS_UMBRAL", "0.57"))
# Filtros de valor exacto y los valores que admite cada uno, leídos del CSV.
CATEGORY_FILTERS = (
    "distrito",
    "carretera",
    "tipo_accidente",
    "tipo_colision",
    "ubicacion",
    "tipo_via",
    "estado_firme",
    "circulacion",
)
DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
SUMAS = {
    "heridos_leves": "heridos leves",
    "heridos_graves": "heridos graves",
    "victimas_mortales": "víctimas mortales",
    "grave": "partes graves",
}


def _key(text: str) -> str:
    """Compara sin mayúsculas, tildes ni espacios o puntos."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return "".join(ch for ch in plain.lower() if ch.isalnum())


def _plain(text: str) -> str:
    """Minúsculas, sin tildes y con un solo espacio entre palabras."""
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(plain.lower().split())


DATA = load_rows().reset_index(drop=True)
VOCAB = {field: sorted(DATA[field].dropna().unique()) for field in CATEGORY_FILTERS}
DATA["fecha_num"] = DATA["fecha"].str.replace("-", "").astype(int)
DATA["mes"] = DATA["fecha"].str.slice(0, 7)
DATA["dia_semana"] = pd.to_datetime(DATA["fecha"]).dt.dayofweek.map(lambda day: DIAS[day])
DATA["hora_del_dia"] = DATA["hora_decimal"].astype(int)
DATA["_texto"] = DATA["descripcion"].fillna("").map(_plain)


class Filtros(BaseModel):
    """Condiciones exactas sobre los campos del parte. Son opcionales y se cumplen todas a la vez."""

    distrito: str | None = Field(
        None, description="Distrito, por ejemplo TETUAN, CENTRO o SAN BLAS."
    )
    carretera: str | None = Field(
        None,
        description="M30, A1, A2, A3, A4, A42, A5, M11, M23, M500, M607 o AV.ANDALUCIA.",
    )
    tipo_accidente: str | None = Field(
        None,
        description="Colision entre vehiculos, Salida de via, Vuelco, Colisión obstáculo, Atropello u Otros.",
    )
    tipo_colision: str | None = Field(
        None,
        description="COLISIÓN POR ALCANCE, COLISIÓN LATERAL, COLISIÓN MEDIANA, COLISIÓN FRONTAL u Otro.",
    )
    ubicacion: str | None = Field(None, description="SUPERFICIE o TÚNEL.")
    tipo_via: str | None = Field(
        None, description="TRONCO, VIA DE SERVICIO, RAMAL, TRANSFER, TUNEL o TABLERO."
    )
    estado_firme: str | None = Field(None, description="Seco y limpio, Mojado, Húmedo u Otros.")
    circulacion: str | None = Field(None, description="FLUIDA, DENSA o CONGESTIONADA.")
    fecha_desde: str | None = Field(
        None, description="Primera fecha admitida, AAAA-MM-DD. Los datos son de 2024."
    )
    fecha_hasta: str | None = Field(None, description="Última fecha admitida, AAAA-MM-DD.")
    solo_graves: bool = Field(
        False, description="True para partes con heridos graves o víctimas mortales."
    )
    con_heridos: bool = Field(
        False, description="True para partes con algún herido o víctima mortal."
    )
    con_fallecidos: bool = Field(False, description="True para partes con víctimas mortales.")
    con_motos: bool = Field(False, description="True para partes con motos implicadas.")
    con_pesados: bool = Field(
        False, description="True para partes con vehículos pesados implicados."
    )


def _match(field: str, value: str) -> str | None:
    wanted = _key(value)
    for option in VOCAB[field]:
        if _key(option) == wanted:
            return option
    partial = [option for option in VOCAB[field] if wanted and wanted in _key(option)]
    if not partial and field == "distrito":
        # El nombre oficial es más largo que el del CSV: «Puente de Vallecas», «Moncloa-Aravaca».
        partial = [option for option in VOCAB[field] if _key(option) in wanted]
    return partial[0] if len(partial) == 1 else None


def _fecha_num(value: str) -> int | None:
    try:
        return int(date.fromisoformat(value.strip()).strftime("%Y%m%d"))
    except ValueError:
        return None


def _resolve(filtros: Filtros | None) -> tuple[dict, str | None]:
    """Valida los filtros. Devuelve los valores ya normalizados o un mensaje de error."""
    filtros = filtros or Filtros()
    resolved: dict = {"categorias": {}, "desde": None, "hasta": None, "fuente": filtros}
    for field in CATEGORY_FILTERS:
        value = getattr(filtros, field)
        if not value:
            continue
        option = _match(field, value)
        if option is None:
            return resolved, (
                f"El valor «{value}» no existe en {field}. "
                f"Valores válidos: {', '.join(VOCAB[field])}."
            )
        resolved["categorias"][field] = option
    for name, target in (("fecha_desde", "desde"), ("fecha_hasta", "hasta")):
        value = getattr(filtros, name)
        if not value:
            continue
        number = _fecha_num(value)
        if number is None:
            return resolved, (
                f"{name} debe ser una fecha real en formato AAAA-MM-DD; se recibió «{value}»."
            )
        resolved[target] = number
    if resolved["desde"] and resolved["hasta"] and resolved["desde"] > resolved["hasta"]:
        return resolved, "fecha_desde es posterior a fecha_hasta: revisa el orden de las fechas."
    return resolved, None


def _pinecone_filter(resolved: dict) -> dict | None:
    filtros: Filtros = resolved["fuente"]
    clauses: list[dict] = [
        {field: {"$eq": option}} for field, option in resolved["categorias"].items()
    ]
    if resolved["desde"] is not None:
        clauses.append({"fecha_num": {"$gte": resolved["desde"]}})
    if resolved["hasta"] is not None:
        clauses.append({"fecha_num": {"$lte": resolved["hasta"]}})
    if filtros.solo_graves:
        clauses.append({"grave": {"$eq": True}})
    if filtros.con_heridos:
        clauses.append(
            {
                "$or": [
                    {"heridos_leves": {"$gt": 0}},
                    {"heridos_graves": {"$gt": 0}},
                    {"victimas_mortales": {"$gt": 0}},
                ]
            }
        )
    if filtros.con_fallecidos:
        clauses.append({"victimas_mortales": {"$gt": 0}})
    if filtros.con_motos:
        clauses.append({"motos_implicadas": {"$gt": 0}})
    if filtros.con_pesados:
        clauses.append({"pesados_implicados": {"$gt": 0}})
    return {"$and": clauses} if clauses else None


def _select(resolved: dict, texto_contiene: list[str] | None) -> pd.DataFrame:
    """Filas del CSV que cumplen los filtros y contienen alguna de las expresiones."""
    filtros: Filtros = resolved["fuente"]
    mask = pd.Series(True, index=DATA.index)
    for field, option in resolved["categorias"].items():
        mask &= DATA[field] == option
    if resolved["desde"] is not None:
        mask &= DATA["fecha_num"] >= resolved["desde"]
    if resolved["hasta"] is not None:
        mask &= DATA["fecha_num"] <= resolved["hasta"]
    if filtros.solo_graves:
        mask &= DATA["grave"] == 1
    if filtros.con_heridos:
        mask &= (
            (DATA["heridos_leves"] > 0)
            | (DATA["heridos_graves"] > 0)
            | (DATA["victimas_mortales"] > 0)
        )
    if filtros.con_fallecidos:
        mask &= DATA["victimas_mortales"] > 0
    if filtros.con_motos:
        mask &= DATA["motos_implicadas"] > 0
    if filtros.con_pesados:
        mask &= DATA["pesados_implicados"] > 0
    terms = [_plain(term) for term in texto_contiene or [] if _plain(term)]
    if terms:
        found = pd.Series(False, index=DATA.index)
        for term in terms:
            # Desde el principio de palabra: «ardi» encuentra «ardiendo», pero no «guardia».
            found |= DATA["_texto"].str.contains(rf"(?<!\w){re.escape(term)}", regex=True)
        mask &= found
    return DATA[mask]


def _applied(resolved: dict, texto_contiene: list[str] | None) -> str:
    """Describe los filtros que se han aplicado de verdad, para que el agente lo compruebe."""
    filtros: Filtros = resolved["fuente"]
    parts = [f"{field} = {option}" for field, option in resolved["categorias"].items()]
    if filtros.fecha_desde:
        parts.append(f"fecha desde {filtros.fecha_desde}")
    if filtros.fecha_hasta:
        parts.append(f"fecha hasta {filtros.fecha_hasta}")
    for flag, label in (
        ("solo_graves", "solo graves"),
        ("con_heridos", "con heridos"),
        ("con_fallecidos", "con víctimas mortales"),
        ("con_motos", "con motos"),
        ("con_pesados", "con pesados"),
    ):
        if getattr(filtros, flag):
            parts.append(label)
    terms = [term for term in texto_contiene or [] if _plain(term)]
    if terms:
        parts.append("la descripción contiene " + " o ".join(f"«{term}»" for term in terms))
    return "; ".join(parts) if parts else "ninguno (todos los partes)"


def _format(meta: dict, text: str) -> str:
    # Pinecone devuelve los enteros como float: 1.0 vuelve a ser 1.
    meta = {
        key: int(value) if isinstance(value, float) and value.is_integer() else value
        for key, value in meta.items()
    }
    cabecera = [
        str(meta.get("numero_incidencia")),
        f"{meta.get('fecha')} {meta.get('hora')}",
        str(meta.get("distrito")),
        f"{meta.get('carretera', 'sin carretera')} {meta.get('localizacion')}",
    ]
    datos = [
        f"vehículos: {meta.get('vehiculos_implicados', 'sin dato')}",
        f"motos: {meta.get('motos_implicadas')}",
        f"pesados: {meta.get('pesados_implicados')}",
        f"heridos leves: {meta.get('heridos_leves', 'sin dato')}",
        f"heridos graves: {meta.get('heridos_graves')}",
        f"víctimas mortales: {meta.get('victimas_mortales')}",
        f"grave: {'sí' if meta.get('grave') else 'no'}",
    ]
    if "unidad_samur_id" in meta:
        datos.append(f"unidad SAMUR: {meta['unidad_samur_id']}")
    return f"[{' | '.join(cabecera)}]\n{' · '.join(datos)}\n{text}"


def _format_row(row: dict) -> str:
    meta = row_metadata(row)
    descripcion = row["descripcion"].strip() if meta["tiene_descripcion"] else SIN_DESCRIPCION
    return _format(meta, f"{row_summary(row)}\nDescripción: {descripcion}")


def _sums(rows: pd.DataFrame) -> list[int]:
    return [int(rows[field].sum()) for field in SUMAS]


def buscar_descripciones(pregunta: str, k: int = 5, filtros: Filtros | None = None) -> str:
    """Busca partes de accidentes por significado y devuelve la fila completa de cada uno.

    La búsqueda compara la pregunta con un resumen del parte más su descripción.
    Úsala para saber qué ocurrió o cómo. Devuelve solo los k partes más parecidos:
    no sirve para contar ni para listar todos los que cumplen una condición. Para palabras
    concretas (fuga, incendio, grúa, el nombre de un hospital) es mejor listar_partes.

    Args:
        pregunta: Texto de la consulta, en lenguaje natural.
        k: Número de partes a devolver (máximo 20).
        filtros: Condiciones exactas que deben cumplir los partes.
    """
    resolved, error = _resolve(filtros)
    if error:
        return error
    # La herramienta no puede lanzar excepciones: cortarían la respuesta en streaming.
    try:
        with _busqueda:
            hits = _almacen().similarity_search(
                pregunta, k=max(1, min(k, MAX_K)), filter=_pinecone_filter(resolved)
            )
    except Exception as error:
        return f"No se han podido consultar los partes ({type(error).__name__}: {error})."
    header = f"Filtros aplicados: {_applied(resolved, None)}"
    if not hits:
        return f"{header}\nNo hay partes que coincidan con la búsqueda y los filtros."
    return "\n\n".join([header, *(_format(doc.metadata, doc.page_content) for doc in hits)])


def _resumen(rows: pd.DataFrame, medir: str | None) -> list[str]:
    """Proporciones y medias de un grupo, calculadas aquí para que el modelo no las haga de cabeza."""
    partes = len(rows)
    celdas = [f"{formato(100 * rows['grave'].sum() / partes)} %"]
    if medir:
        datos = rows[medir].dropna()
        celdas.extend(
            [formato(datos.mean()), formato(datos.median()), formato(datos.max())]
            if len(datos)
            else ["sin dato"] * 3
        )
    return celdas


def contar_partes(
    filtros: Filtros | None = None,
    texto_contiene: list[str] | None = None,
    agrupar_por: Literal[
        "distrito",
        "carretera",
        "tipo_accidente",
        "tipo_colision",
        "ubicacion",
        "tipo_via",
        "estado_firme",
        "circulacion",
        "mes",
        "dia_semana",
        "hora_del_dia",
    ]
    | None = None,
    medir: Literal[
        "vehiculos_implicados",
        "motos_implicadas",
        "pesados_implicados",
        "heridos_leves",
        "heridos_graves",
        "victimas_mortales",
    ]
    | None = None,
) -> str:
    """Cuenta de forma exacta los partes que cumplen unas condiciones, sobre todas las filas.

    Devuelve el número de partes, la suma de heridos leves, heridos graves, víctimas
    mortales y partes graves, y el porcentaje de partes graves. Con agrupar_por añade el
    desglose por ese campo y lo que pesa cada grupo. Úsala siempre que pidan cuántos,
    totales, medias, comparaciones o rankings.

    Args:
        filtros: Condiciones exactas que deben cumplir los partes.
        texto_contiene: Comienzos de palabra o frases; cuenta los partes cuya descripción
            contiene alguno, sin distinguir mayúsculas ni tildes. Pasa raíces y sinónimos, no
            una sola forma: ["incendi", "arde", "ardi", "fuego", "llamas"]. De un nombre, sus
            variantes: ["12 de octubre", "12 octubre", "doce de octubre"].
        agrupar_por: Campo por el que desglosar el recuento.
        medir: Campo del que dar la media, la mediana y el máximo por parte.
    """
    resolved, error = _resolve(filtros)
    if error:
        return error
    rows = _select(resolved, texto_contiene)
    lines = [
        f"Filtros aplicados: {_applied(resolved, texto_contiene)}",
        f"Partes: {len(rows)} de {len(DATA)}",
    ]
    if rows.empty:
        return "\n".join(lines)
    lines.append(
        " · ".join(f"{label}: {value}" for label, value in zip(SUMAS.values(), _sums(rows)))
    )
    medidas = [f"{nombre} de {medir} por parte" for nombre in ("media", "mediana", "máximo")]
    columnas = ["% de partes graves", *(medidas if medir else [])]
    lines.append(
        " · ".join(f"{label}: {value}" for label, value in zip(columnas, _resumen(rows, medir)))
    )
    for campo in dict.fromkeys(["heridos_leves", *([medir] if medir else [])]):
        if vacios := int(rows[campo].isna().sum()):
            lines.append(f"Sin dato de {campo}: {vacios} partes; no entran en su suma ni en su media.")
    if agrupar_por:
        groups = list(rows.groupby(agrupar_por, dropna=False, sort=True))
        if agrupar_por == "dia_semana":
            groups.sort(key=lambda item: DIAS.index(item[0]))
        elif agrupar_por not in ("mes", "hora_del_dia"):
            groups.sort(key=lambda item: -len(item[1]))
        lines.append("")
        lines.append(" | ".join([agrupar_por, "partes", "% de los partes", *SUMAS.values(), *columnas]))
        for key, group in groups:
            label = "sin dato" if pd.isna(key) else str(key)
            peso = f"{formato(100 * len(group) / len(rows))} %"
            celdas = [label, len(group), peso, *_sums(group), *_resumen(group, medir)]
            lines.append(" | ".join(str(celda) for celda in celdas))
    return "\n".join(lines)


def listar_partes(
    filtros: Filtros | None = None,
    texto_contiene: list[str] | None = None,
    limite: int = 20,
    recientes_primero: bool = False,
) -> str:
    """Lista todos los partes que cumplen unas condiciones, ordenados por fecha.

    No ordena por parecido: devuelve las filas que cumplen los filtros, completas.
    Úsala cuando pidan «todos los…» o cuando busquen un nombre o una palabra literal
    en la descripción (un hospital, una calle, una grúa).

    Args:
        filtros: Condiciones exactas que deben cumplir los partes.
        texto_contiene: Comienzos de palabra o frases; lista los partes cuya descripción
            contiene alguno, sin distinguir mayúsculas ni tildes. Pasa raíces y sinónimos, no
            una sola forma: ["incendi", "arde", "ardi", "fuego", "llamas"].
        limite: Número máximo de partes a devolver (máximo 50).
        recientes_primero: True para empezar por los más recientes.
    """
    resolved, error = _resolve(filtros)
    if error:
        return error
    rows = _select(resolved, texto_contiene).sort_values(
        ["fecha", "hora"], ascending=not recientes_primero
    )
    header = f"Filtros aplicados: {_applied(resolved, texto_contiene)}"
    if rows.empty:
        return f"{header}\nNingún parte cumple estas condiciones."
    shown = rows.head(max(1, min(limite, MAX_LISTA)))
    count = (
        f"{len(rows)} partes cumplen las condiciones; se muestran los {len(shown)} "
        f"{'más recientes' if recientes_primero else 'primeros'}."
        if len(shown) < len(rows)
        else f"{len(rows)} partes cumplen las condiciones; se muestran todos."
    )
    blocks = [_format_row(row) for row in shown.to_dict("records")]
    return "\n\n".join([f"{header}\n{count}", *blocks])


def _documento(value: str) -> str | None:
    """Identificador del documento a partir de su id o de su título, sin mayúsculas ni tildes."""
    wanted = _key(value)
    nombres = {
        doc_id: (_key(doc_id), _key(fuente["titulo"])) for doc_id, fuente in cargar_fuentes().items()
    }
    for doc_id, keys in nombres.items():
        if wanted in keys:
            return doc_id
    partial = [
        doc_id for doc_id, keys in nombres.items() if wanted and any(wanted in key for key in keys)
    ]
    return partial[0] if len(partial) == 1 else None


def _format_procedimiento(doc, score: float) -> str:
    meta = doc.metadata
    cabecera = [
        f"pág. {int(meta['pagina'])}",
        f"para {meta.get('audiencia', 'sin dato')}",
        f"similitud {score:.2f}",
    ]
    return f"[{doc.id}] {' · '.join(cabecera)}\n{doc.page_content}"


def buscar_procedimientos(situacion: str, k: int = 6, documento: str | None = None) -> str:
    """Busca cómo actuar ante una situación en los procedimientos médicos de la Comunidad de Madrid.

    Devuelve pasajes de los documentos oficiales. Cada pasaje empieza por su referencia
    entre corchetes, que es lo que hay que citar, seguida de la página, a quién va dirigido
    y el parecido con la consulta; debajo van el documento, su año, la sección y el texto.
    Solo devuelve pasajes con parecido suficiente. Salvo que se fije un documento, los dos
    mejores de cada uno van por delante y el resto completa los huecos.
    No conoce los partes: describe tú la situación, con una sola necesidad por búsqueda
    (una para retirar el casco, otra para la hemorragia): si las juntas, no encuentra ninguna.

    Args:
        situacion: Una frase en español con vocabulario clínico: mecanismo del accidente, estado de la víctima y actuación que se busca. Por ejemplo, «inmovilización cervical de un paciente con traumatismo» o «retirada del casco a un motorista». Sin carretera, distrito, fecha ni número de incidencia.
        k: Número de pasajes a devolver (máximo 8).
        documento: Para buscar en un solo documento: summa-enfermeria (manual de enfermería del SUMMA 112, 2015: trauma, quemados, RCP, múltiples víctimas, intoxicaciones, fármacos), ventilacion (manual de ventilación del SUMMA 112, 2026: vía aérea y ventilación), plan-ictus (2021), codigo-infarto (2013), primeros-auxilios (guía para padres y madres, 2017: niños) o centros-escolares (accidentes en colegios, 2008). Si no existe, se devuelve la lista válida.
    """
    filtro = None
    if documento:
        doc_id = _documento(documento)
        if doc_id is None:
            return (
                f"El documento «{documento}» no existe. "
                f"Documentos válidos: {', '.join(cargar_fuentes())}."
            )
        filtro = {"doc_id": {"$eq": doc_id}}

    # La herramienta no puede lanzar excepciones: cortarían la respuesta en streaming.
    try:
        with _busqueda:
            candidatos = _almacen().similarity_search_with_score(
                situacion, k=CANDIDATOS, filter=filtro, namespace=NAMESPACE
            )
    except Exception as error:
        return f"No se han podido consultar los procedimientos ({type(error).__name__}: {error})."
    if not candidatos:
        return "No hay procedimientos indexados. Ejecuta: python procedimientos.py indexar"

    candidatos.sort(key=lambda item: item[1], reverse=True)
    limite = max(1, min(k, MAX_K_PROCEDIMIENTOS))
    elegidos, reserva = [], []
    por_documento: dict[str, int] = {}
    for doc, score in candidatos:
        if score < UMBRAL:
            break
        doc_id = doc.metadata.get("doc_id", "")
        if not documento and por_documento.get(doc_id, 0) >= MAX_POR_DOCUMENTO:
            reserva.append((doc, score))
            continue
        por_documento[doc_id] = por_documento.get(doc_id, 0) + 1
        elegidos.append((doc, score))
    # El tope evita que un manual grande tape a las guías breves; si sobra sitio, no limita.
    elegidos = elegidos[:limite]
    elegidos += reserva[: limite - len(elegidos)]
    if not elegidos:
        return (
            "No hay procedimientos suficientemente relacionados con esa situación "
            f"(mejor similitud: {candidatos[0][1]:.2f}; mínimo: {UMBRAL:.2f})."
        )
    elegidos.sort(key=lambda item: item[1], reverse=True)
    return "\n\n".join(_format_procedimiento(doc, score) for doc, score in elegidos)


def _texto_pasajes(refs: list[str]) -> dict[str, str]:
    """Texto indexado de cada pasaje, con su encabezado."""
    vectores = _almacen().index.fetch(ids=refs, namespace=NAMESPACE).vectors
    return {ref: vectores[ref].metadata.get("text", "") for ref in refs if ref in vectores}


def leer_pasaje(ref: str) -> str:
    """Devuelve un pasaje de los procedimientos con el anterior y el siguiente del documento.

    Sirve para comprobar si un pasaje citado está cortado: una advertencia, una dosis
    infantil o el final de una lista pueden haber quedado en el trozo de al lado.

    Args:
        ref: Referencia del pasaje, por ejemplo summa-enfermeria#p0601#01.
    """
    ref = ref.strip().strip("[]")
    cita = resolver_ref(ref)
    if cita is None:
        return f"La referencia «{ref}» no existe."
    doc_id, pagina = ref.split("#")[0], cita["pagina"]
    try:
        ids = sorted(
            item
            for numero in (pagina - 1, pagina, pagina + 1)
            for lote in _almacen().index.list(
                prefix=f"{doc_id}#p{numero:04d}#", namespace=NAMESPACE
            )
            for item in lote
        )
        if ref not in ids:
            return f"La referencia «{ref}» no existe."
        posicion = ids.index(ref)
        vecinos = ids[max(0, posicion - 1) : posicion + 2]
        textos = _texto_pasajes(vecinos)
    except Exception as error:
        return f"No se ha podido leer el pasaje ({type(error).__name__}: {error})."
    return "\n\n".join(f"[{item}]\n{textos.get(item, '')}" for item in vecinos)


def _texto_mensajes(messages: list, tipos: tuple[str, ...]) -> str:
    return "\n".join(
        message.content if isinstance(message.content, str) else str(message.content)
        for message in messages
        if getattr(message, "type", None) in tipos
    )


@tool(response_format="content_and_artifact")
def calcular(
    concepto: str,
    expresion: str,
    variables: dict[str, float],
    runtime: ToolRuntime,
    unidad: str = "",
    ref: str | None = None,
) -> tuple[str, dict | None]:
    """Hace una cuenta con datos de la pregunta o de las otras herramientas.

    Úsala para toda cifra que no venga ya calculada: porcentajes y diferencias entre
    recuentos, o una dosis, un volumen o un índice con la fórmula de un procedimiento.
    Haz una llamada por resultado. Si una cuenta usa el resultado de otra, pásalo en variables.

    Args:
        concepto: Qué se calcula, por ejemplo «Volumen de cristaloide en 24 horas».
        expresion: Cuenta con punto decimal y los operadores + - * / **, paréntesis, min, max,
            round, sqrt y abs. Los datos van como nombres: «4 * peso * superficie»,
            «100 * graves / total».
        variables: Valor de cada nombre, por ejemplo {"peso": 70, "superficie": 20}.
        unidad: Unidad del resultado: ml, ml/h, mg, %, partes…
        ref: Referencia del pasaje del que sale la fórmula. Es obligatoria si la expresión lleva
            constantes: se comprueba que cada una aparezca en ese pasaje. No hace falta para
            100, 60 y 1000, que son conversiones.
    """
    messages = runtime.state["messages"]
    pasaje = ""
    if ref:
        ref = ref.strip().strip("[]")
        if resolver_ref(ref) is None or f"[{ref}]" not in _texto_mensajes(messages, ("tool",)):
            return f"La referencia «{ref}» no ha salido de buscar_procedimientos.", None
        try:
            texto = _texto_pasajes([ref]).get(ref, "")
        except Exception as error:
            return f"No se ha podido leer el pasaje ({type(error).__name__}: {error}).", None
        # La primera línea es el encabezado: su año y sus números de capítulo no son constantes.
        pasaje = texto.partition("\n")[2]
    try:
        calculo = calcular_expresion(
            concepto,
            expresion,
            variables,
            unidad,
            ref,
            pasaje,
            valores(_texto_mensajes(messages, ("human", "tool"))),
        )
    except ErrorCalculo as error:
        return f"No se ha hecho la cuenta. {error}", None
    return describir(calculo), calculo


HERRAMIENTAS = [
    buscar_descripciones,
    contar_partes,
    listar_partes,
    buscar_procedimientos,
    calcular,
]
