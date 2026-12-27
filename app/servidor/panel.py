"""Cifras del panel. Cada gráfico ignora el filtro de su propia dimensión, para que se vea
la selección dentro del conjunto (el mes elegido entre los doce, el distrito entre los 21)."""

import re
from functools import lru_cache

import numpy as np
import pandas as pd

from . import datos

REDONDEO = 1


def _n(valor) -> float | None:
    return None if valor is None or pd.isna(valor) else round(float(valor), REDONDEO)


@lru_cache(maxsize=1)
def _hospitales() -> dict[str, str]:
    """Nombre corto con tildes de cada hospital del catálogo, por su nombre en mayúsculas."""
    tabla = datos.dataset("hospitales_limpio")
    sobra = re.compile(r"^(Fundación )?Hospital (General |Central de la Defensa )?(Universitario )?(de |del )?")
    return {f.nombre_corto.removeprefix("H. "): sobra.sub("", f.nombre) for f in tabla.itertuples()}


def _hospital(nombre: str) -> str:
    return _hospitales().get(datos.clave_hospital(nombre)) or nombre.capitalize()


def opciones() -> dict:
    tabla = datos.distritos().sort_values("nombre")
    categorias = sorted(datos.activaciones()["categoria"].dropna().unique())
    return {
        "distritos": [{"id": int(f.distrito_id), "nombre": f.nombre} for f in tabla.itertuples()],
        "meses": [{"id": i + 1, "nombre": nombre.capitalize()} for i, nombre in enumerate(datos.MESES)],
        "categorias": categorias,
        "franjas": [{"id": clave, "nombre": nombre} for clave, nombre, *_ in datos.FRANJAS],
        "grupos": datos.GRUPOS,
    }


def _horas(franja: str | None) -> tuple[int, int] | None:
    return next(((desde, hasta) for clave, _, desde, hasta in datos.FRANJAS if clave == franja), None)


def _grupos(tabla: pd.DataFrame, clave: str) -> list[dict]:
    """Activaciones de cada valor de una columna, de más a menos, con las cifras que las explican."""
    dentro = tabla["tiempo"].le(tabla["objetivo"]).where(tabla["tiempo"].notna() & tabla["objetivo"].notna())
    resumen = tabla.assign(dentro=dentro.astype("float")).groupby(clave).agg(
        activaciones=("alta", "size"), tiempo=("tiempo", "median"), alta=("alta", "mean"),
        edad=("edad", "median"), dentro=("dentro", "mean"),
    )  # fmt: skip
    return [
        {"nombre": f.Index, "activaciones": int(f.activaciones), "tiempo": _n(f.tiempo), "alta": _n(100 * f.alta),
         "edad": _n(f.edad), "dentro": _n(100 * f.dentro)}
        for f in resumen.sort_values("activaciones", ascending=False).itertuples()
    ]  # fmt: skip


def _accidentes(tabla: pd.DataFrame, clave: str) -> dict:
    """Por valor de una columna: accidentes graves, con moto y con el firme mojado o húmedo."""
    return tabla.assign(
        moto=tabla["motos_implicadas"].gt(0), mojado=tabla["estado_firme"].isin(["Mojado", "Húmedo"])
    ).groupby(clave)[["grave", "moto", "mojado"]].sum().astype(int).to_dict("index")


def calcular(distrito: int | None, mes: int | None, categoria: str | None, franja: str | None) -> dict:
    a = datos.activaciones()
    horas = _horas(franja)
    mascaras = {
        "distrito": a["distrito_id"].eq(distrito) if distrito else None,
        "mes": a["mes"].eq(mes) if mes else None,
        "categoria": a["categoria"].eq(categoria) if categoria else None,
        "franja": a["hora"].ge(horas[0]) & a["hora"].lt(horas[1]) if horas else None,
    }

    def filas(*sin: str) -> pd.DataFrame:
        activa = [m for clave, m in mascaras.items() if m is not None and clave not in sin]
        return a[np.logical_and.reduce(activa)] if activa else a

    todo = filas()
    dias = datos.DIAS_MES[mes - 1] if mes else sum(datos.DIAS_MES)

    por_mes = filas("mes").groupby("mes").agg(total=("alta", "size"), tiempo=("tiempo", "median"), alta=("alta", "mean"))
    por_hora = filas("franja").groupby("hora").agg(
        total=("tiempo", "size"), tiempo=("tiempo", "median"), alta=("alta", "mean")
    )
    por_prioridad = {fila["nombre"]: fila for fila in _grupos(todo, "prioridad")}
    del_tipo = datos.activaciones().drop_duplicates("tipo").set_index("tipo")
    camas = {
        f.nombre_corto.removeprefix("H. "): int(f.camas)
        for f in datos.dataset("hospitales_limpio").dropna(subset=["camas"]).itertuples()
    }
    flota = datos.dataset("unidades_samur_limpio")["tipo_unidad"].value_counts()
    # Mapas de calor: cada uno ignora los filtros de sus dos ejes.
    mes_hora = filas("mes", "franja").groupby(["mes", "hora"])["tiempo"].agg(["size", "median"])
    categoria_hora = filas("categoria", "franja").groupby(["categoria", "hora"])["tiempo"].agg(["size", "median"])

    por_distrito = filas("distrito").groupby("distrito_id").agg(
        activaciones=("tiempo", "size"), tiempo=("tiempo", "median"), alta=("alta", "mean")
    )
    principales = filas("distrito").groupby(["distrito_id", "categoria"]).size().reset_index(name="n")
    principales = principales.sort_values("n", ascending=False).drop_duplicates("distrito_id")
    principal = dict(zip(principales["distrito_id"], principales["categoria"]))
    distritos = []
    for f in datos.distritos().itertuples():
        d = por_distrito.loc[f.distrito_id] if f.distrito_id in por_distrito.index else None
        cuenta = int(d["activaciones"]) if d is not None else 0
        distritos.append({
            "id": int(f.distrito_id),
            "nombre": f.nombre,
            "activaciones": cuenta,
            "por_1000": _n(1000 * cuenta / f.poblacion),
            "tiempo": _n(d["tiempo"]) if d is not None else None,
            "alta": _n(100 * d["alta"]) if d is not None else None,
            "renta": int(f.renta_media_hogar),
            "mayores": _n(f.pct_mayores_65),
            "vulnerabilidad": round(float(f.indice_vulnerabilidad), 2),
            "poblacion": int(f.poblacion),
            "grupo": int(f.grupo),
            "principal": principal.get(f.distrito_id),
            "densidad": int(round(f.densidad_hab_km2)),
            "extranjeros": _n(f.pct_extranjeros),
            "paro": _n(f.tasa_paro),
            "centros_salud": None if pd.isna(f.num_centros_salud) else int(f.num_centros_salud),
        })  # fmt: skip

    acc = datos.accidentes()
    acc_hora = acc[acc["mes"].eq(mes)] if mes else acc
    acc_todo = acc_hora[acc_hora["hora_num"].ge(horas[0]) & acc_hora["hora_num"].lt(horas[1])] if horas else acc_hora
    acc_por_hora = acc_hora.groupby("hora_num").agg(total=("grave", "size"), graves=("grave", "sum"))
    colision = acc_todo.groupby("tipo_colision").size().sort_values(ascending=False)
    acc_franja = acc[acc["hora_num"].ge(horas[0]) & acc["hora_num"].lt(horas[1])] if horas else acc
    acc_por_mes = acc_franja.groupby("mes").agg(total=("grave", "size"), graves=("grave", "sum"))
    carreteras = acc_todo.groupby("carretera").size().sort_values(ascending=False).head(8)
    dia_hora = acc_hora.groupby(["dia", "hora_num"])["grave"].agg(["size", "sum"])
    acc_colision, acc_via = _accidentes(acc_todo, "tipo_colision"), _accidentes(acc_todo, "carretera")
    acc_mes = _accidentes(acc_franja, "mes")
    festivos = datos.festivos()

    return {
        "kpis": {
            "activaciones": int(len(todo)),
            "por_dia": _n(len(todo) / dias),
            "tiempo": _n(todo["tiempo"].median()),
            "tiempo_p90": _n(todo["tiempo"].quantile(0.9)) if len(todo) else None,
            "alta": _n(100 * todo["alta"].mean()) if len(todo) else None,
            "traslados": int(todo["hospital"].notna().sum()),
            "accidentes": int(len(acc_todo)),
            "accidentes_graves": int(acc_todo["grave"].sum()),
            "accidentes_moto": int(acc_todo["motos_implicadas"].gt(0).sum()),
            "heridos": int(acc_todo[["heridos_leves", "heridos_graves"]].sum().sum()),
            "fallecidos": int(acc_todo["victimas_mortales"].sum()),
        },
        "meses": [
            {"id": i + 1, "nombre": datos.MESES_CORTOS[i],
             "por_dia": _n(por_mes["total"].get(i + 1, 0) / datos.DIAS_MES[i]),
             "activaciones": int(por_mes["total"].get(i + 1, 0)), "tiempo": _n(por_mes["tiempo"].get(i + 1)),
             "alta": _n(100 * por_mes["alta"].get(i + 1, np.nan)), "festivos": festivos.get(i + 1, 0)}
            for i in range(12)
        ],
        "horas": [
            {"hora": h, "activaciones": int(por_hora["total"].get(h, 0)), "tiempo": _n(por_hora["tiempo"].get(h)),
             "alta": _n(100 * por_hora["alta"].get(h, np.nan))}
            for h in range(24)
        ],
        "prioridades": [
            {**por_prioridad.get(nombre, {"activaciones": 0}), "nombre": nombre.capitalize()}
            for nombre in ("alta", "media", "baja")
        ],
        "categorias": _grupos(filas("categoria"), "categoria"),
        "tipos": [
            {**fila, "categoria": del_tipo["categoria"].get(fila["nombre"]),
             "prioridad": del_tipo["prioridad"].get(fila["nombre"]), "objetivo": _n(del_tipo["objetivo"].get(fila["nombre"]))}
            for fila in _grupos(todo, "tipo")[:8]
        ],
        "hospitales": [
            {**fila, "nombre": _hospital(fila["nombre"]), "camas": camas.get(datos.clave_hospital(fila["nombre"]))}
            for fila in _grupos(todo, "hospital")[:8]
        ],
        # UVI, SVB y VIR son siglas; MOTO y JEFATURA, no.
        "unidades": [
            {**fila, "nombre": fila["nombre"] if len(fila["nombre"]) <= 3 else fila["nombre"].capitalize(),
             "vehiculos": int(flota.get(fila["nombre"], 0))}
            for fila in _grupos(todo, "unidad")
        ],
        "distritos": distritos,
        # Activaciones de cada mes (fila) en cada hora (columna).
        "mes_hora": [[int(mes_hora["size"].get((m, h), 0)) for h in range(24)] for m in range(1, 13)],
        "mes_hora_tiempo": [[_n(mes_hora["median"].get((m, h))) for h in range(24)] for m in range(1, 13)],
        "categoria_hora": [
            {"nombre": c, "horas": [int(categoria_hora["size"].get((c, h), 0)) for h in range(24)],
             "tiempos": [_n(categoria_hora["median"].get((c, h))) for h in range(24)]}
            for c in sorted(a["categoria"].dropna().unique())
        ],
        "accidentes": {
            # Accidentes de cada día de la semana (fila, desde el lunes) en cada hora (columna).
            "dia_hora": [[int(dia_hora["size"].get((dia, h), 0)) for h in range(24)] for dia in range(7)],
            "dia_hora_graves": [[int(dia_hora["sum"].get((dia, h), 0)) for h in range(24)] for dia in range(7)],
            "meses": [
                {"id": i + 1, "nombre": datos.MESES_CORTOS[i],
                 "accidentes": int(acc_por_mes["total"].get(i + 1, 0)),
                 "graves": int(acc_por_mes["graves"].get(i + 1, 0)), "mojado": acc_mes.get(i + 1, {}).get("mojado", 0)}
                for i in range(12)
            ],
            "carreteras": [
                {"nombre": re.sub(r"^([AM])(\d)", r"\1-\2", k), "accidentes": int(v), **acc_via[k]} for k, v in carreteras.items()
            ],
            "horas": [
                {"hora": h,
                 "sin_graves": int(acc_por_hora["total"].get(h, 0) - acc_por_hora["graves"].get(h, 0)),
                 "graves": int(acc_por_hora["graves"].get(h, 0))}
                for h in range(24)
            ],
            "colision": [
                {"nombre": k.replace("COLISIÓN ", "").capitalize(), "accidentes": int(v),
                 **acc_colision[k]}
                for k, v in colision.items()
            ],
        },
    }  # fmt: skip


def lista_datasets() -> list[dict]:
    salida = []
    for nombre, descripcion in datos.DATASETS.items():
        tabla = datos.dataset(nombre)
        archivo = datos.LIMPIOS / f"{nombre}.csv"
        salida.append({"id": nombre, "descripcion": descripcion, "archivo": archivo.name,
                       "carpeta": datos.LIMPIOS.name, "bytes": archivo.stat().st_size,
                       "filas": int(len(tabla)), "columnas": int(tabla.shape[1])})  # fmt: skip
    return salida


def pagina_dataset(nombre: str, pagina: int, tam: int) -> dict:
    tabla = datos.dataset(nombre)
    trozo = tabla.iloc[pagina * tam : (pagina + 1) * tam]
    filas = trozo.astype(object).where(trozo.notna(), None).values.tolist()
    return {"columnas": list(tabla.columns), "filas": filas, "total": int(len(tabla)),
            "perfil": datos.perfil(nombre)}  # fmt: skip
