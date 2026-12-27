"""Carga los datasets limpios una vez y los deja listos para filtrar y agregar."""

import json
import math
from functools import lru_cache
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
LIMPIOS = ROOT / "data_clean"
CLUSTERING = ROOT / "1_3_clustering" / "datos"

MESES = ["ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO",
         "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"]  # fmt: skip
MESES_CORTOS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
DIAS_MES = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]  # 2024 es bisiesto
# Las mismas franjas que usa el modelo de volumen (caso 1.1).
FRANJAS = [
    ("madrugada", "Madrugada (0–6 h)", 0, 6),
    ("manana", "Mañana (6–12 h)", 6, 12),
    ("tarde", "Tarde (12–18 h)", 12, 18),
    ("noche", "Noche (18–24 h)", 18, 24),
]
GRUPOS = ["Denso y vulnerable", "Acomodado y envejecido", "Periférico y disperso"]

DATASETS = {
    "activaciones_limpio": "Activaciones del SAMUR en 2024, una fila por activación",
    "accidentes_clean": "Partes de accidentes de tráfico en la M-30 y sus accesos",
    "distritos_limpio": "Los 21 distritos: población, superficie y recursos",
    "socioeconomico_limpio": "Indicadores sociales y económicos por distrito",
    "tipos_emergencia_clean": "Catálogo de tipos de emergencia con prioridad y tiempo objetivo",
    "bases_samur_limpio": "Bases del SAMUR con su ubicación y unidades asignadas",
    "unidades_samur_limpio": "Vehículos del SAMUR: tipo, base, antigüedad y estado",
    "hospitales_limpio": "Hospitales de referencia: tipo, camas y urgencias",
    "calendario_limpio": "Calendario de 2024: festivos, eventos y vacaciones",
    "meteo_limpio": "Meteorología diaria de 2024 con los huecos rellenados",
    "meteo_limpio_con_nulos": "Meteorología diaria de 2024 con los huecos originales",
}


def _utm30_a_lonlat(x: float, y: float) -> list[float]:
    """ETRS89 / UTM huso 30N a longitud y latitud (serie de Krüger, error de milímetros)."""
    a, f, k0 = 6378137.0, 1 / 298.257222101, 0.9996
    e2 = f * (2 - f)
    ep2 = e2 / (1 - e2)
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    mu = (y / k0) / (a * (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256))
    fi = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
        + (151 * e1**3 / 96) * math.sin(6 * mu)
        + (1097 * e1**4 / 512) * math.sin(8 * mu)
    )
    seno, coseno, tangente = math.sin(fi), math.cos(fi), math.tan(fi)
    n = a / math.sqrt(1 - e2 * seno**2)
    t, c = tangente**2, ep2 * coseno**2
    r = a * (1 - e2) / (1 - e2 * seno**2) ** 1.5
    d = (x - 500000) / (n * k0)
    lat = fi - (n * tangente / r) * (
        d**2 / 2
        - (5 + 3 * t + 10 * c - 4 * c**2 - 9 * ep2) * d**4 / 24
        + (61 + 90 * t + 298 * c + 45 * t**2 - 252 * ep2 - 3 * c**2) * d**6 / 720
    )
    lon = (
        d
        - (1 + 2 * t + c) * d**3 / 6
        + (5 - 2 * c + 28 * t - 3 * c**2 + 8 * ep2 + 24 * t**2) * d**5 / 120
    ) / coseno
    return [round(math.degrees(lon) - 3, 5), round(math.degrees(lat), 5)]


@lru_cache(maxsize=1)
def limites() -> dict:
    """Límites oficiales de los distritos, en coordenadas geográficas."""
    origen = json.loads((CLUSTERING / "distritos_madrid.geojson").read_text(encoding="utf-8"))

    def anillo(puntos):
        return [_utm30_a_lonlat(x, y) for x, y, *_ in puntos]

    features = []
    for feature in origen["features"]:
        geometria = feature["geometry"]
        if geometria["type"] == "Polygon":
            coordenadas = [anillo(a) for a in geometria["coordinates"]]
        else:
            coordenadas = [[anillo(a) for a in poligono] for poligono in geometria["coordinates"]]
        features.append({
            "type": "Feature",
            "id": int(feature["properties"]["COD_DIS_TX"]),
            "properties": {"id": int(feature["properties"]["COD_DIS_TX"])},
            "geometry": {"type": geometria["type"], "coordinates": coordenadas},
        })  # fmt: skip
    return {"type": "FeatureCollection", "features": features}


@lru_cache(maxsize=1)
def distritos() -> pd.DataFrame:
    """Una fila por distrito: nombre para mostrar, indicadores sociales y grupo del caso 1.3."""
    origen = json.loads((CLUSTERING / "distritos_madrid.geojson").read_text(encoding="utf-8"))
    nombres = {
        int(f["properties"]["COD_DIS_TX"]): f["properties"]["NOMBRE"].replace(" - ", "-")
        for f in origen["features"]
    }
    tabla = pd.read_csv(LIMPIOS / "socioeconomico_limpio.csv").rename(
        columns={"poblacion_2024": "poblacion"}
    )
    tabla["nombre"] = tabla["distrito_id"].map(nombres)
    grupos = json.loads((CLUSTERING / "verificacion_resultados.json").read_text(encoding="utf-8"))
    tabla["grupo"] = tabla["distrito"].map(dict(zip(grupos["distritos"], grupos["labels"])))
    return tabla.set_index("distrito_id", drop=False)


@lru_cache(maxsize=1)
def activaciones() -> pd.DataFrame:
    tabla = pd.read_csv(LIMPIOS / "activaciones_limpio.csv")
    tipos = pd.read_csv(LIMPIOS / "tipos_emergencia_clean.csv").set_index("codigo")
    unidades = pd.read_csv(LIMPIOS / "unidades_samur_limpio.csv").set_index("unidad_id")
    ids = distritos().set_index("distrito")["distrito_id"]
    return pd.DataFrame({
        "mes": tabla["mes"].map({nombre: i + 1 for i, nombre in enumerate(MESES)}).astype("int8"),
        "hora": pd.to_numeric(tabla["hora_solicitud"].str.slice(0, 2), errors="coerce"),
        "distrito_id": tabla["distrito"].map(ids),  # vacío si no consta o es de fuera de Madrid
        "tipo": tabla["tipo_emergencia"],
        "categoria": tabla["tipo_emergencia"].map(tipos["categoria_correcta"]),
        "alta": tabla["prioridad"].eq("alta"),
        "prioridad": tabla["prioridad"],
        "tiempo": tabla["tiempo_de_respuesta"],
        "hospital": tabla["hospital"].where(tabla["hospital"].ne("NO CONSTA")),
        "unidad": tabla["unidad_id"].map(unidades["tipo_unidad"]),
        "edad": tabla["paciente_edad"],
        "objetivo": tabla["tipo_emergencia"].map(tipos["tiempo_respuesta_objetivo_min_correcto"]),
    })  # fmt: skip


@lru_cache(maxsize=1)
def accidentes() -> pd.DataFrame:
    tabla = pd.read_csv(LIMPIOS / "accidentes_clean.csv")
    tabla["mes"] = pd.to_datetime(tabla["fecha"]).dt.month
    tabla["hora_num"] = tabla["hora_decimal"].astype(int)
    tabla["dia"] = pd.to_datetime(tabla["fecha"]).dt.dayofweek  # 0 es lunes
    return tabla


@lru_cache(maxsize=1)
def bases() -> list[dict]:
    """Bases del catálogo limpio en su sitio real.

    Las coordenadas del CSV son aproximadas y a tres bases les falta alguna, así que cada una se sitúa en la base
    del SAMUR-Protección Civil de su distrito, según las direcciones que publica el Ayuntamiento.
    """
    ubicacion = pd.read_csv(Path(__file__).with_name("bases_ubicacion.csv"))
    ids = distritos().set_index("distrito")["distrito_id"]
    tabla = pd.read_csv(LIMPIOS / "bases_samur_limpio.csv").drop(columns=["latitud", "longitud"])
    return [
        {
            "nombre": f"Base {f.numero} · {f.nombre.removeprefix('Base ')}",
            "direccion": f.direccion,
            "lon": f.longitud,
            "lat": f.latitud,
            "unidades": int(f.unidades_asignadas),
            "tipo": f.tipo.capitalize().replace("Satelite", "Satélite"),
            "distrito": int(ids[f.distrito]),
        }
        for f in tabla.merge(ubicacion, on="base_id", validate="one_to_one").itertuples()
    ]


def clave_hospital(nombre: str) -> str:
    """Nombre de un hospital en las activaciones, reducido al nombre corto del catálogo."""
    return nombre.removeprefix("HOSPITAL ").removeprefix("CENTRAL DE LA DEFENSA ").removeprefix("DE ")


@lru_cache(maxsize=1)
def festivos() -> dict[int, int]:
    """Festivos de cada mes de 2024."""
    calendario = pd.read_csv(LIMPIOS / "calendario_limpio.csv")
    mes = pd.to_datetime(calendario["fecha"], dayfirst=True).dt.month
    return calendario["festivo"].ne("NO_FESTIVO").groupby(mes).sum().astype(int).to_dict()


@lru_cache(maxsize=1)
def hospitales() -> list[dict]:
    """Hospitales del catálogo limpio, situados con las coordenadas de OpenStreetMap (el CSV no las trae)."""
    ubicacion = pd.read_csv(Path(__file__).with_name("hospitales_ubicacion.csv"))
    traslados = activaciones()["hospital"].map(clave_hospital, na_action="ignore").value_counts()
    tabla = pd.read_csv(LIMPIOS / "hospitales_limpio.csv").merge(ubicacion, on="hospital_id", validate="one_to_one")
    return [
        {
            "nombre": f.nombre,
            "lon": f.longitud,
            "lat": f.latitud,
            "tipo": f.tipo.capitalize().replace("Publico", "Público"),
            "camas": None if pd.isna(f.camas) else int(f.camas),
            "urgencias": bool(f.urgencias_24h),
            "helipuerto": bool(f.helipad),
            "traslados": int(traslados.get(f.nombre_corto.removeprefix("H. "), 0)),
        }
        for f in tabla.itertuples()
    ]


@lru_cache(maxsize=16)
def dataset(nombre: str) -> pd.DataFrame:
    if nombre not in DATASETS:
        raise KeyError(nombre)
    return pd.read_csv(LIMPIOS / f"{nombre}.csv", low_memory=False)


@lru_cache(maxsize=16)
def perfil(nombre: str) -> list[dict]:
    """Resumen de cada columna: huecos, valores distintos y rango o valor más frecuente."""
    tabla = dataset(nombre)
    salida = []
    for columna in tabla.columns:
        serie = tabla[columna]
        llenos = serie.dropna()
        ficha = {
            "vacios": round(100 * float(serie.isna().mean()), 1),
            "distintos": int(llenos.nunique()),
            "min": None,
            "max": None,
            "media": None,
            "frecuente": None,
        }
        if pd.api.types.is_numeric_dtype(serie) and not pd.api.types.is_bool_dtype(serie) and len(llenos):
            ficha.update(min=float(llenos.min()), max=float(llenos.max()))
            # La media de un identificador o de un año no dice nada.
            if not columna.endswith("_id") and not columna.startswith("año"):
                ficha["media"] = float(llenos.mean())
        elif 0 < ficha["distintos"] < len(llenos):
            ficha["frecuente"] = str(llenos.mode().iloc[0])
        salida.append(ficha)
    return salida
