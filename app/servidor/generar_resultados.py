"""Reúne los resultados de los cinco casos en resultados.json, que es lo que enseña el panel.

    python -m servidor.generar_resultados        (desde app/)

Lo que se puede recalcular se recalcula aquí: las predicciones del modelo de volumen guardado,
los perfiles de los grupos de distritos y el catálogo del triaje. Las tablas que salen de una
ejecución larga (validación cruzada, factores de riesgo, evaluación del RAG) se copian de la
salida ya guardada del notebook o del README que se cita en cada bloque.
"""

import json
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance

from . import datos

ROOT = datos.ROOT
SALIDA = Path(__file__).with_name("resultados.json")


def _nombre_variable(columna: str) -> str:
    if columna.startswith("distrito_"):
        nombres = datos.distritos().set_index("distrito")["nombre"]
        return f"Distrito {nombres[columna.removeprefix('distrito_')]}"
    if columna.startswith("franja_horaria_"):
        return f"Franja de {columna.split('. ')[1].split(' (')[0].lower()}"
    return {
        "poblacion": "Población",
        "densidad_hab_km2": "Densidad de población",
        "pct_mayores_65": "Mayores de 65 años (%)",
        "poblacion_mayor_65": "Población mayor de 65 años",
        "hospitales_por_100k": "Hospitales por 100.000 hab.",
        "num_comisarias": "Comisarías",
        "num_colegios": "Colegios",
        "num_centros_salud": "Centros de salud",
        "parques_m2_habitante": "Parques por habitante",
        "rango_termico_medio": "Rango térmico medio",
        "humedad_media": "Humedad media",
        "renta_media_hogar": "Renta media por hogar",
        "superficie_km2": "Superficie",
        "edad_media": "Edad media",
        "pct_extranjeros": "Población extranjera (%)",
        "tasa_paro": "Tasa de paro",
        "indice_vulnerabilidad": "Índice de vulnerabilidad",
        "num_hospitales": "Hospitales",
        "base_samur": "Base del SAMUR en el distrito",
        "codigo_postal_principal": "Código postal",
        "riesgo_lluvia_densidad": "Lluvia × densidad",
        "riesgo_calor_mayores": "Calor × mayores de 65",
    }.get(columna, columna.replace("_", " ").capitalize())


def volumen() -> dict:
    carpeta = ROOT / "1_1_volume" / "datasets_modelos"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        guardado = joblib.load(carpeta / "modelo_samur_def.pkl")
    modelo = guardado["modelo"]
    x = pd.read_csv(carpeta / "X_test.csv")
    y = pd.read_csv(carpeta / "y_test.csv").iloc[:, 0].to_numpy()
    predicho = modelo.predict(x)
    error = y - predicho
    columnas_distrito = [c for c in x.columns if c.startswith("distrito_")]
    distrito = x[columnas_distrito].idxmax(axis=1).str.removeprefix("distrito_")
    # El distrito que falta entre las columnas es la categoría de referencia.
    distrito = distrito.where(x[columnas_distrito].sum(axis=1) > 0, "ARGANZUELA")
    distrito = distrito.map(datos.distritos().set_index("distrito")["nombre"])
    importancia = permutation_importance(
        modelo, x, y, scoring="neg_root_mean_squared_error", n_repeats=15, random_state=42, n_jobs=-1
    )
    orden = np.argsort(importancia.importances_mean)[::-1][:8]
    return {
        "titulo": "Volumen de intervenciones",
        "fuente": "1_1_volume/4.Training_Validation-comparation.ipynb y datasets_modelos/",
        "modelo": "Voting: 35 % Random Forest + 65 % HistGradientBoosting",
        "unidad": "distrito × mes × franja horaria",
        "muestra": {"filas": 1008, "train": int(806), "test": int(len(y)), "variables": int(x.shape[1])},
        "metricas": {
            "mae": round(float(np.abs(error).mean()), 2),
            "rmse": round(float(np.sqrt((error**2).mean())), 2),
            "wape": round(float(100 * np.abs(error).sum() / y.sum()), 2),
            "r2": round(float(1 - (error**2).sum() / ((y - y.mean()) ** 2).sum()), 4),
            "sesgo": round(float(error.mean()), 2),
        },
        # Salida guardada del notebook: validación cruzada de 5 particiones sobre train.
        "validacion": [
            {"modelo": "Regresión lineal", "rmse": 31.92, "mae": 23.60, "r2": 0.8864},
            {"modelo": "Ridge", "rmse": 31.93, "mae": 23.54, "r2": 0.8866},
            {"modelo": "Poisson", "rmse": 29.88, "mae": 20.17, "r2": 0.8997},
            {"modelo": "Random Forest", "rmse": 24.63, "mae": 16.96, "r2": 0.9317},
            {"modelo": "HistGradientBoosting", "rmse": 22.69, "mae": 16.37, "r2": 0.9424},
            {"modelo": "Voting 35/65", "rmse": 22.15, "mae": 15.66, "r2": 0.9453},
        ],
        "puntos": [
            {"real": int(r), "predicho": round(float(p), 1), "distrito": d}
            for r, p, d in zip(y, predicho, distrito)
        ],
        "importancia": [
            {"variable": _nombre_variable(x.columns[i]),
             "aumento_rmse": round(float(importancia.importances_mean[i]), 1)}
            for i in orden
        ],
        "conclusiones": [
            "El modelo estima cuántas intervenciones habrá en un distrito, un mes y una franja "
            "horaria con un error medio de 14 intervenciones (9,8 % del volumen real).",
            "Los modelos de árboles superan a los lineales: la demanda depende de combinaciones "
            "de distrito y hora, no de efectos que se suman.",
            "Centro y la franja horaria son lo que más pesa. Los mayores errores también están en "
            "Centro, donde la población presente no es la empadronada.",
            "No predice días concretos: el dato abierto solo trae mes y hora. Falta comprobarlo "
            "con meses posteriores a los de entrenamiento.",
        ],
    }  # fmt: skip


def gravedad() -> dict:
    """Cifras de la salida guardada de 1_2_severity/modelling.ipynb (secciones 5, 7 y 8)."""
    return {
        "titulo": "Gravedad de los accidentes",
        "fuente": "1_2_severity/modelling.ipynb",
        "modelo": "Explainable Boosting Machine (EBM)",
        "muestra": {"accidentes": 1945, "graves": 39, "train_graves": 31, "test_graves": 8},
        "metricas": {
            "pr_auc_cv": 0.235, "pr_auc_cv_sd": 0.125, "tasa_base": 0.020,
            "pr_auc_test": 0.100, "ic_test": [0.031, 0.295],
            "graves_detectados": 5, "graves_test": 8, "avisos": 66, "test": 389,
        },
        "validacion": [
            {"modelo": "EBM", "pr_auc": 0.235},
            {"modelo": "Regresión logística", "pr_auc": 0.197},
            {"modelo": "ExtraTrees", "pr_auc": 0.194},
            {"modelo": "Random Forest", "pr_auc": 0.188},
            {"modelo": "CatBoost", "pr_auc": 0.183},
            {"modelo": "LightGBM", "pr_auc": 0.105},
            {"modelo": "Naive Bayes", "pr_auc": 0.063},
        ],
        # % de accidentes graves con y sin cada factor (train) y odds ratio ajustada con su IC del 95 %.
        "factores": [
            {"factor": "Moto implicada", "con": 8.4, "sin": 0.6, "odds": 11.23, "ic": [6.15, 21.97]},
            {"factor": "Noche (22–5 h)", "con": 6.2, "sin": 1.5, "odds": 3.26, "ic": [1.49, 6.33]},
            {"factor": "Colisión por alcance", "con": 1.1, "sin": 3.2, "odds": 0.63, "ic": [0.32, 1.16]},
            {"factor": "Tráfico denso", "con": 0.7, "sin": 2.5, "odds": 0.38, "ic": [0.17, 0.74]},
        ],
        "conclusiones": [
            "Solo 39 de 1.945 accidentes son graves (2 %). El EBM llega a una PR-AUC de 0,235, unas "
            "doce veces la tasa base, pero con 31 casos graves para aprender el margen es amplio (±0,125).",
            "En el test detecta 5 de los 8 graves avisando en 66 de 389 accidentes.",
            "Dos factores de riesgo se sostienen con todos los métodos: que haya una moto "
            "implicada (8,4 % de graves frente a 0,6 %) y que sea de noche (6,2 % frente a 1,5 %).",
            "El tráfico denso y las colisiones por alcance van asociados a menos gravedad. Con "
            "firme mojado no hubo ningún grave en 163 accidentes: no permite estimar un efecto.",
        ],
    }  # fmt: skip


def segmentacion() -> dict:
    tabla = pd.read_csv(datos.CLUSTERING / "tabla_distritos.csv")
    comprobacion = json.loads((datos.CLUSTERING / "verificacion_resultados.json").read_text())
    tabla["grupo"] = tabla["distrito"].map(dict(zip(comprobacion["distritos"], comprobacion["labels"])))
    nombres = datos.distritos().set_index("distrito")["nombre"]
    grupos = []
    for indice, nombre in enumerate(datos.GRUPOS):
        g = tabla[tabla["grupo"] == indice]
        grupos.append({
            "grupo": nombre,
            "distritos": int(len(g)),
            "nombres": sorted(nombres[d] for d in g["distrito"]),
            "activaciones": int(comprobacion["cluster_totales"][str(indice)]),
            "renta": int(round(g["renta_media_hogar"].mean(), -2)),
            "densidad": int(round(g["densidad_hab_km2"].mean(), -2)),
            "mayores": round(float(g["pct_mayores_65"].mean()), 1),
            "por_1000": round(float(g["activaciones_por_1000hab"].mean()), 1),
            "tiempo": round(float(g["tiempo_respuesta_medio_min"].mean()), 1),
        })  # fmt: skip
    correlacion = tabla["densidad_hab_km2"].corr(tabla["tiempo_respuesta_medio_min"])
    return {
        "titulo": "Segmentación de distritos",
        "fuente": "1_3_clustering/segmentacion_final_distritos.ipynb y datos/",
        "modelo": "KMeans, k = 3, 9 variables",
        "metricas": {
            "silueta": round(comprobacion["silueta"], 3),
            "distritos": int(len(tabla)),
            "correlacion_densidad_tiempo": round(float(correlacion), 2),
            "ari_sin_centro": 1.0, "ari_ward": 0.331,
        },
        "grupos": grupos,
        "puntos": [
            {"distrito": nombres[f.distrito], "grupo": int(f.grupo),
             "densidad": round(f.densidad_hab_km2 / 1000, 1), "tiempo": round(f.tiempo_respuesta_medio_min, 1)}
            for f in tabla.itertuples()
        ],
        "conclusiones": [
            "Los 21 distritos se reparten en tres perfiles: denso y vulnerable (9), acomodado y "
            "envejecido (5) y periférico y disperso (7).",
            "El grupo denso concentra el 57 % de las activaciones. Centro, con 141 por 1.000 "
            "residentes, triplica la media.",
            "Cuanto más denso es el distrito, antes llega el SAMUR: de 6,5 minutos en Chamberí a "
            "10,7 en Barajas.",
            "Los grupos son exploratorios: la silueta es 0,27 y cambian con otro algoritmo "
            "(ARI 0,33 frente a Ward). No se ve que más vulnerabilidad traiga más emergencias.",
        ],
    }  # fmt: skip


def rag() -> dict:
    """Tabla de evaluación del README (sección «Pruebas» del caso 2.1)."""
    return {
        "titulo": "Agente de consulta (RAG)",
        "fuente": "README.md, caso 2.1, y 2_1_rag/evaluacion/",
        "modelo": "Claude Opus 5.5 con cinco herramientas y un juez",
        "metricas": {"partes": 1962, "pasajes": 3617, "documentos": 6,
                     "correctas": 16, "preguntas": 16, "segundos": 18},
        "evaluacion": [
            {"prueba": "Preguntas que el agente responde bien", "antes": "11 de 16", "ahora": "16 de 16"},
            {"prueba": "Consultas con un pasaje pertinente entre los 6 primeros", "antes": "19 de 24", "ahora": "21 de 24"},
            {"prueba": "Consultas ajenas que devuelven algún pasaje", "antes": "0 de 12", "ahora": "0 de 12"},
            {"prueba": "Errores puestos a propósito que detecta el juez", "antes": "—", "ahora": "30 de 30"},
            {"prueba": "Respuestas correctas que el juez rechaza", "antes": "—", "ahora": "1 de 14"},
            {"prueba": "Tiempo mediano por pregunta", "antes": "11 s", "ahora": "18 s"},
        ],
        "conclusiones": [
            "Las cifras salen de un recuento exacto sobre los 1.962 partes, no del modelo: las "
            "cinco preguntas de contar que antes fallaban ahora se responden.",
            "Cada paso de actuación cita la página del procedimiento oficial y un segundo agente "
            "comprueba la respuesta contra las fuentes antes de enseñarla.",
            "La comprobación cuesta tiempo: 18 segundos de mediana y alrededor de un minuto "
            "cuando el juez pide una corrección.",
            "Los conjuntos de prueba son pequeños y se usaron para ajustar el sistema. Falta la "
            "revisión de personal sanitario.",
        ],
    }  # fmt: skip


def triaje() -> dict:
    carpeta = ROOT / "2_2_triage"
    catalogo = pd.read_csv(carpeta / "datos" / "catalogo_agente.csv")
    relatos = pd.read_csv(carpeta / "datos" / "relatos_evaluacion.csv")
    cruce = catalogo.groupby(["categoria", "prioridad"]).size().unstack(fill_value=0)
    cruce = cruce.loc[cruce.sum(axis=1).sort_values(ascending=False).index]
    dificultad = relatos["dificultad"].value_counts()
    return {
        "titulo": "Agente de triaje",
        "fuente": "2_2_triage/ y cleaning/limpieza_tipos_emergencia.py",
        "modelo": "Una llamada al LLM elige el tipo; el catálogo fija la prioridad",
        "metricas": {
            "tipos": int(len(catalogo)),
            "con_medico": int(catalogo["requiere_medico"].sum()),
            "relatos": int(len(relatos)),
            "claros": int(dificultad.get("clara", 0)),
            "ambiguos": int(dificultad.get("ambigua", 0)),
            "no_emergencia": int(dificultad.get("fuera_catalogo", 0)),
        },
        "catalogo": [
            {"categoria": categoria, **{p: int(fila.get(p, 0)) for p in ("alta", "media", "baja")}}
            for categoria, fila in cruce.iterrows()
        ],
        "evaluado": False,
        "conclusiones": [
            "El modelo solo elige el tipo de emergencia. La prioridad, si hace falta médico y el "
            "tiempo objetivo se leen del catálogo, así que no puede inventarse una urgencia.",
            "Si el relato es ambiguo, propone hasta dos preguntas para quien llama. Si la duda "
            "sigue, se queda con el tipo más urgente y lo marca como dudoso.",
            "El catálogo limpio tiene 39 tipos y 22 de ellos son de prioridad alta, con llegada "
            "en 6 u 8 minutos.",
            "La evaluación con los 141 relatos (infra-triaje, coste y latencia) está pendiente de "
            "ejecutar con el modelo.",
        ],
    }  # fmt: skip


def generar() -> dict:
    return {
        "volumen": volumen(),
        "gravedad": gravedad(),
        "segmentacion": segmentacion(),
        "rag": rag(),
        "triaje": triaje(),
    }


if __name__ == "__main__":
    resultados = generar()
    SALIDA.write_text(json.dumps(resultados, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Escrito {SALIDA} ({SALIDA.stat().st_size / 1024:.0f} KB)")
