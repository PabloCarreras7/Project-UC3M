"""Referencia sin LLM para el caso 2.2: vecino más cercano.

Compara el relato con los ejemplos y señales clave de cada tipo del catálogo
(TF-IDF de fragmentos de caracteres + similitud del coseno) y se queda con el
tipo más parecido. Si nada se parece lo suficiente, lo trata como fuera de
catálogo. No pregunta nunca al operador.

Sirve para medir cuánto aporta el LLM: si el agente no gana claramente a esto,
su coste no está justificado.
"""
from __future__ import annotations

import time

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from agente import cargar_catalogo

UMBRAL_FUERA = 0.12


class VecinoMasCercano:
    def __init__(self, catalogo: pd.DataFrame | None = None, umbral: float = UMBRAL_FUERA):
        self.cat = cargar_catalogo() if catalogo is None else catalogo
        self.por_id = self.cat.set_index("tipo_id")
        self.umbral = umbral
        textos, etiquetas = [], []
        for r in self.cat.itertuples():
            for t in [r.descripcion, r.senales_clave, *r.ejemplos.split("|")]:
                textos.append(t.strip().lower())
                etiquetas.append(r.tipo_id)
        self.etiquetas = etiquetas
        self.vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self.matriz = self.vec.fit_transform(textos)

    def triar(self, relato: str, responder=None) -> dict:
        t0 = time.perf_counter()
        sim = cosine_similarity(self.vec.transform([relato.lower()]), self.matriz)[0]
        i = sim.argmax()
        tipo = int(self.etiquetas[i]) if sim[i] >= self.umbral else None
        fila = self.por_id.loc[tipo] if tipo is not None else None
        return {
            "tipo_id": tipo,
            "tipo": None if fila is None else fila["codigo"],
            "prioridad": None if fila is None else fila["prioridad"],
            "requiere_medico": None if fila is None else bool(fila["requiere_medico"]),
            "tiempo_objetivo_min": None if fila is None else int(fila["tiempo_objetivo_min"]),
            "dudoso": False,
            "tipo_id_primera_llamada": tipo,
            "preguntas": [],
            "pregunto": False,
            "razon": f"similitud {sim[i]:.2f}",
            "llamadas": 0,
            "latencia_s": time.perf_counter() - t0,
            "coste_usd": 0.0,
            "tokens_entrada": 0,
            "tokens_cache_leidos": 0,
            "tokens_salida": 0,
        }
