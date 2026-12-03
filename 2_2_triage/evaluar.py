"""Evalúa el agente de triaje sobre los relatos sintéticos.

Métricas (las que pidió Bluetab):
- infra-triaje: la prioridad asignada es menor que la correcta. Es el error peligroso.
  Se da sobre todas las emergencias y sobre las de prioridad alta.
- coste: dólares por relato y por cada 1.000 relatos.
- latencia: segundos por relato, media y percentil 95.
Además, como contexto: acierto del tipo, sobre-triaje, cuántas veces pregunta y
si acierta más después de preguntar.

Uso:
    python 2_2_triage/evaluar.py --metodo sin_llm
    python 2_2_triage/evaluar.py --metodo llm                      # Gemini 3.8 Flash
    python 2_2_triage/evaluar.py --metodo llm --limite 20 --pausa 5   # prueba corta
    python 2_2_triage/evaluar.py --metodo llm --modelo claude-sonnet-5-5
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

AQUI = Path(__file__).resolve().parent
RELATOS = AQUI / "datos" / "relatos_evaluacion.csv"
RESULTADOS = AQUI / "resultados"
NIVEL = {"alta": 3, "media": 2, "baja": 1, None: 0}
SIN_RESPUESTA = "Quien llama no sabe dar más datos."


def nivel(p) -> int:
    return NIVEL.get(None if pd.isna(p) else p, 0)


def metricas(df: pd.DataFrame) -> dict:
    emerg = df[df.tipo_id_esperado.notna()]
    altas = emerg[emerg.prioridad_esperada == "alta"]
    infra = emerg.nivel_pred < emerg.nivel_esp
    sobre = df.nivel_pred > df.nivel_esp
    acierto = (df.tipo_id_pred.astype("Int64") == df.tipo_id_esperado.astype("Int64")).fillna(False) | (
        df.tipo_id_pred.isna() & df.tipo_id_esperado.isna())
    amb = df[df.dificultad == "ambigua"]
    fuera = df[df.dificultad == "fuera_catalogo"]
    return {
        "relatos": int(len(df)),
        "infra_triaje_pct": round(100 * infra.mean(), 1),
        "infra_triaje_n": int(infra.sum()),
        "infra_triaje_en_alta_pct": round(100 * (altas.nivel_pred < 3).mean(), 1),
        "sobre_triaje_pct": round(100 * sobre.mean(), 1),
        "acierto_tipo_pct": round(100 * acierto.mean(), 1),
        "acierto_claras_pct": round(100 * acierto[df.dificultad == "clara"].mean(), 1),
        "acierto_ambiguas_antes_pct": round(100 * (
            amb.tipo_id_primera_llamada.astype("Int64") == amb.tipo_id_esperado.astype("Int64")
        ).fillna(False).mean(), 1),
        "acierto_ambiguas_despues_pct": round(100 * acierto[df.dificultad == "ambigua"].mean(), 1),
        "fuera_catalogo_detectados": f"{int(fuera.tipo_id_pred.isna().sum())}/{len(fuera)}",
        "pregunta_pct": round(100 * df.pregunto.mean(), 1),
        "latencia_media_s": round(df.latencia_s.mean(), 3),
        "latencia_p95_s": round(float(np.percentile(df.latencia_s, 95)), 3),
        "coste_medio_usd": round(df.coste_usd.mean(), 5),
        "coste_por_1000_usd": round(1000 * df.coste_usd.mean(), 2),
        "reintentos_por_limites": int(df.reintentos.sum()),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--metodo", choices=["llm", "sin_llm"], default="llm")
    ap.add_argument("--modelo", default=None, help="Solo para --metodo llm")
    ap.add_argument("--limite", type=int, default=None, help="Evaluar solo N relatos (muestra estratificada)")
    ap.add_argument("--pausa", type=float, default=0,
                    help="Segundos de espera entre relatos, para no pasar el límite del plan gratuito. "
                         "No cuenta en la latencia.")
    args = ap.parse_args()

    relatos = pd.read_csv(RELATOS, dtype={"tipo_id_esperado": "Int64"}, keep_default_na=True)
    relatos["respuesta_alertante"] = relatos.respuesta_alertante.fillna("")
    if args.limite:
        # Muestra estratificada para que una prueba corta tenga de todo.
        n = len(relatos)
        relatos = pd.concat([
            g.sample(min(len(g), max(1, args.limite * len(g) // n)), random_state=0)
            for _, g in relatos.groupby("dificultad")
        ]).sort_values("relato_id")

    if args.metodo == "sin_llm":
        from sin_llm import VecinoMasCercano
        agente, nombre = VecinoMasCercano(), "sin_llm"
    else:
        from agente import AgenteTriaje, MODELO
        agente = AgenteTriaje(modelo=args.modelo or MODELO)
        nombre = f"llm_{agente.modelo}"

    prioridad = agente.por_id["prioridad"]
    print(f"Evaluando {len(relatos)} relatos con {nombre}...", flush=True)
    filas = []
    for i, r in enumerate(relatos.itertuples(), 1):
        respuesta = r.respuesta_alertante or SIN_RESPUESTA
        res = agente.triar(r.relato, responder=lambda _preguntas, resp=respuesta: resp)
        filas.append({
            "relato_id": r.relato_id, "relato": r.relato, "dificultad": r.dificultad,
            "tipo_id_esperado": r.tipo_id_esperado,
            "prioridad_esperada": None if pd.isna(r.tipo_id_esperado) else prioridad[int(r.tipo_id_esperado)],
            "tipo_id_pred": res["tipo_id"], "prioridad_pred": res["prioridad"],
            "tipo_id_primera_llamada": res["tipo_id_primera_llamada"],
            "dudoso": res["dudoso"], "pregunto": res["pregunto"], "preguntas": " / ".join(res["preguntas"]), "razon": res["razon"],
            "llamadas": res["llamadas"], "latencia_s": res["latencia_s"], "coste_usd": res["coste_usd"],
            "tokens_entrada": res["tokens_entrada"], "tokens_cache_leidos": res["tokens_cache_leidos"],
            "tokens_salida": res["tokens_salida"], "reintentos": res.get("reintentos", 0),
        })
        print(f"{i}/{len(relatos)} {r.relato_id} esperado {r.tipo_id_esperado} -> {res['tipo_id']} "
              f"({res['latencia_s']:.1f} s{', preguntó' if res['pregunto'] else ''})", flush=True)
        if args.pausa:
            time.sleep(args.pausa)

    df = pd.DataFrame(filas)
    df["tipo_id_pred"] = df.tipo_id_pred.astype("Int64")
    df["tipo_id_primera_llamada"] = pd.to_numeric(df.tipo_id_primera_llamada, errors="coerce").astype("Int64")
    df["nivel_esp"] = df.prioridad_esperada.map(nivel)
    df["nivel_pred"] = df.prioridad_pred.map(nivel)
    m = metricas(df)

    RESULTADOS.mkdir(exist_ok=True)
    df.to_csv(RESULTADOS / f"predicciones_{nombre}.csv", index=False)
    (RESULTADOS / f"metricas_{nombre}.json").write_text(json.dumps(m, indent=2, ensure_ascii=False))
    resumen = RESULTADOS / "resumen.csv"
    fila = pd.DataFrame([{"metodo": nombre, "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"), **m}])
    if resumen.exists():
        previo = pd.read_csv(resumen)
        fila = pd.concat([previo[previo.metodo != nombre], fila], ignore_index=True)
    fila.to_csv(resumen, index=False)

    print(json.dumps(m, indent=2, ensure_ascii=False))
    fallos = df[df.nivel_pred < df.nivel_esp]
    if len(fallos):
        print("\nInfra-triaje (prioridad menor de la correcta):")
        for f in fallos.itertuples():
            print(f"  {f.relato_id} esperado {f.tipo_id_esperado} ({f.prioridad_esperada}) -> "
                  f"{f.tipo_id_pred} ({f.prioridad_pred}): {f.relato[:70]}")


if __name__ == "__main__":
    main()
