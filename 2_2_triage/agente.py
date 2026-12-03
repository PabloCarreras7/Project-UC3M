"""Agente de triaje del caso 2.2 (arquitectura A: una llamada al LLM).

El LLM solo elige el tipo de emergencia (tipo_id) a partir del relato.
La prioridad, si hace falta médico y el tiempo objetivo se leen del catálogo,
nunca los decide el modelo.

Si el modelo duda, propone hasta dos preguntas para el operador. Con la
respuesta de quien llama se vuelve a clasificar una vez. Si sigue la duda,
se elige el candidato más urgente y el resultado se marca como dudoso.

Funciona con Claude (ANTHROPIC_API_KEY) o con Grok de xAI (XAI_API_KEY).
El proveedor se elige por el nombre del modelo: si empieza por "grok", xAI.

Uso:
    python 2_2_triage/agente.py "Hombre de 60 años con dolor en el pecho"
    TRIAJE_MODELO=grok-4.3 python 2_2_triage/agente.py "..."
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parent
CATALOGO = AQUI / "datos" / "catalogo_agente.csv"
load_dotenv(ROOT / ".env")

MODELO = os.environ.get("TRIAJE_MODELO", "claude-sonnet-5-5")
MAX_PREGUNTAS = 2
ORDEN_PRIORIDAD = {"alta": 3, "media": 2, "baja": 1}

# USD por millón de tokens: entrada, salida, escritura de caché (5 min), lectura de caché.
# Fuente: https://platform.claude.com/docs/en/about-claude/pricing (diciembre de 2026).
PRECIOS = {
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
}

# Grok: USD por millón de tokens: entrada, salida, lectura de caché (la caché es automática).
# Fuente: https://developer.puter.com/tutorials/grok-api-pricing/ (septiembre de 2026).
# Comprobad el precio y el nombre exacto del modelo en la consola de xAI antes de usarlo.
PRECIOS_GROK = {
    "grok-4.3": (1.25, 2.50, 0.20),
    "grok-4.6": (2.00, 6.00, 0.50),
}
URL_XAI = "https://api.x.ai/v1"

HERRAMIENTA = {
    "name": "clasificar_emergencia",
    "description": "Devuelve el tipo de emergencia del catálogo que corresponde al relato.",
    "input_schema": {
        "type": "object",
        "properties": {
            "tipo_id": {
                "type": ["integer", "null"],
                "description": "tipo_id del catálogo. null solo si no es una emergencia sanitaria.",
            },
            "confianza": {"type": "string", "enum": ["alta", "media", "baja"]},
            "candidatos": {
                "type": "array",
                "items": {"type": "integer"},
                "maxItems": 3,
                "description": "Otros tipo_id posibles si dudas. Vacío si la confianza es alta.",
            },
            "preguntas": {
                "type": "array",
                "items": {"type": "string"},
                "maxItems": MAX_PREGUNTAS,
                "description": "Preguntas cortas para que el operador se las haga a quien llama. "
                               "Solo si la confianza no es alta.",
            },
            "razon": {"type": "string", "description": "Una frase con el motivo."},
        },
        "required": ["tipo_id", "confianza", "candidatos", "preguntas", "razon"],
    },
}

INSTRUCCIONES = """Eres el asistente de triaje de la central de comunicaciones del SAMUR-Protección Civil de Madrid.
Un operador escribe lo que cuenta quien llama. Tu tarea es elegir el tipo de emergencia del catálogo.

Reglas:
- Elige un único tipo_id del catálogo. Usa la descripción, las señales clave y los ejemplos de cada tipo.
- Si encajan varios tipos, elige el más específico (por ejemplo, un atropello antes que un accidente genérico).
- Si no es una emergencia sanitaria (trámites, ruidos, objetos perdidos, información), devuelve tipo_id null.
- Si al relato le falta un dato que cambiaría el tipo, pon confianza media o baja, indica los candidatos y
  propón como máximo dos preguntas cortas y concretas para quien llama, como las del Manual de SAMUR:
  "¿Respira como usted?", "¿Responde si le habla?", "¿Desde qué altura se ha caído?".
- Ante la duda entre un tipo grave y uno leve, no descartes el grave: inclúyelo como candidato.
- No decides la prioridad ni los recursos; eso sale del catálogo.

Catálogo (tipo_id | tipo | qué cubre | señales clave | ejemplos):
"""


def cargar_catalogo(ruta: Path = CATALOGO) -> pd.DataFrame:
    return pd.read_csv(ruta)


def texto_catalogo(cat: pd.DataFrame) -> str:
    filas = [
        f"{r.tipo_id} | {r.codigo} | {r.descripcion} | {r.senales_clave} | {r.ejemplos}"
        for r in cat.itertuples()
    ]
    return "\n".join(filas)


def es_grok(modelo: str) -> bool:
    return modelo.startswith("grok")


def coste_usd_grok(modelo: str, uso) -> float:
    if modelo not in PRECIOS_GROK:
        return float("nan")  # precio desconocido: añadidlo a PRECIOS_GROK
    entrada, salida, lec_cache = PRECIOS_GROK[modelo]
    detalles = getattr(uso, "prompt_tokens_details", None)
    leido = (getattr(detalles, "cached_tokens", 0) or 0) if detalles else 0
    return ((uso.prompt_tokens - leido) * entrada + leido * lec_cache
            + uso.completion_tokens * salida) / 1e6


def coste_usd(modelo: str, uso) -> float:
    entrada, salida, esc_cache, lec_cache = PRECIOS.get(modelo, PRECIOS["claude-sonnet-5-5"])
    escrito = getattr(uso, "cache_creation_input_tokens", 0) or 0
    leido = getattr(uso, "cache_read_input_tokens", 0) or 0
    return (uso.input_tokens * entrada + uso.output_tokens * salida
            + escrito * esc_cache + leido * lec_cache) / 1e6


class AgenteTriaje:
    def __init__(self, modelo: str = MODELO, catalogo: pd.DataFrame | None = None, cliente=None):
        self.modelo = modelo
        self.cat = cargar_catalogo() if catalogo is None else catalogo
        self.por_id = self.cat.set_index("tipo_id")
        clave = "XAI_API_KEY" if es_grok(modelo) else "ANTHROPIC_API_KEY"
        if cliente is None and not os.environ.get(clave):
            raise RuntimeError(f"Falta {clave} en el entorno o en el fichero .env")
        if cliente is not None:
            self.cliente = cliente
        elif es_grok(modelo):
            from openai import OpenAI  # la API de xAI es compatible con la de OpenAI
            self.cliente = OpenAI(base_url=URL_XAI, api_key=os.environ["XAI_API_KEY"])
        else:
            import anthropic
            self.cliente = anthropic.Anthropic()
        # El catálogo no cambia entre llamadas: se marca para la caché de prompts,
        # así a partir de la segunda llamada cuesta y tarda bastante menos.
        self.sistema = [{
            "type": "text",
            "text": INSTRUCCIONES + texto_catalogo(self.cat),
            "cache_control": {"type": "ephemeral"},
        }]

    def _llamar(self, relato: str, preguntas: list[str] | None, respuesta: str | None) -> dict:
        mensaje = f"Relato del operador:\n{relato}"
        if preguntas:
            mensaje += ("\n\nEl operador ya ha preguntado a quien llama:\n- " + "\n- ".join(preguntas)
                        + f"\nRespuesta: {respuesta}\nClasifica de nuevo con esta información.")
        if es_grok(self.modelo):
            return self._llamar_grok(mensaje)
        t0 = time.perf_counter()
        r = self.cliente.messages.create(
            model=self.modelo,
            max_tokens=600,
            system=self.sistema,
            tools=[HERRAMIENTA],
            tool_choice={"type": "tool", "name": HERRAMIENTA["name"]},
            messages=[{"role": "user", "content": mensaje}],
        )
        latencia = time.perf_counter() - t0
        salida = next(b.input for b in r.content if b.type == "tool_use")
        return {
            "salida": salida,
            "latencia_s": latencia,
            "coste_usd": coste_usd(self.modelo, r.usage),
            "tokens_entrada": r.usage.input_tokens
            + (r.usage.cache_creation_input_tokens or 0) + (r.usage.cache_read_input_tokens or 0),
            "tokens_cache_leidos": r.usage.cache_read_input_tokens or 0,
            "tokens_salida": r.usage.output_tokens,
        }

    def _llamar_grok(self, mensaje: str) -> dict:
        t0 = time.perf_counter()
        r = self.cliente.chat.completions.create(
            model=self.modelo,
            max_tokens=600,
            messages=[{"role": "system", "content": self.sistema[0]["text"]},
                      {"role": "user", "content": mensaje}],
            tools=[{"type": "function", "function": {
                "name": HERRAMIENTA["name"],
                "description": HERRAMIENTA["description"],
                "parameters": HERRAMIENTA["input_schema"],
            }}],
            tool_choice={"type": "function", "function": {"name": HERRAMIENTA["name"]}},
        )
        latencia = time.perf_counter() - t0
        salida = json.loads(r.choices[0].message.tool_calls[0].function.arguments)
        detalles = getattr(r.usage, "prompt_tokens_details", None)
        leido = (getattr(detalles, "cached_tokens", 0) or 0) if detalles else 0
        return {
            "salida": salida,
            "latencia_s": latencia,
            "coste_usd": coste_usd_grok(self.modelo, r.usage),
            "tokens_entrada": r.usage.prompt_tokens,
            "tokens_cache_leidos": leido,
            "tokens_salida": r.usage.completion_tokens,
        }

    def _valido(self, tipo) -> bool:
        return tipo is not None and int(tipo) in self.por_id.index

    def _mas_urgente(self, tipos: list[int]) -> int | None:
        validos = [int(t) for t in tipos if self._valido(t)]
        if not validos:
            return None
        return max(validos, key=lambda t: (ORDEN_PRIORIDAD[self.por_id.at[t, "prioridad"]],
                                           -self.por_id.at[t, "tiempo_objetivo_min"]))

    def triar(self, relato: str, responder=None) -> dict:
        """Clasifica un relato.

        responder(preguntas) -> str devuelve lo que contesta quien llama. Si es None,
        el agente no pregunta y resuelve la duda con la regla del más urgente.
        """
        llamadas = [self._llamar(relato, None, None)]
        tipo0 = llamadas[-1]["salida"].get("tipo_id")
        if tipo0 is not None and not self._valido(tipo0):
            # tipo_id que no existe en el catálogo: se repite la llamada una vez.
            llamadas.append(self._llamar(relato, None, None))
        primera = llamadas[-1]["salida"]
        final = primera
        preguntas = list(primera.get("preguntas") or [])[:MAX_PREGUNTAS]
        dudoso = primera["confianza"] != "alta" and bool(preguntas or primera.get("candidatos"))
        pregunto = False

        if dudoso and preguntas and responder is not None:
            respuesta = responder(preguntas)
            llamadas.append(self._llamar(relato, preguntas, respuesta))
            final = llamadas[-1]["salida"]
            dudoso = final["confianza"] == "baja"
            pregunto = True

        tipo = final.get("tipo_id")
        if dudoso or (tipo is not None and not self._valido(tipo)):
            # Regla de seguridad: con duda, el candidato más urgente.
            tipo = self._mas_urgente([tipo, *(final.get("candidatos") or [])])

        fila = self.por_id.loc[tipo] if tipo is not None else None
        return {
            "tipo_id": tipo,
            "tipo": None if fila is None else fila["codigo"],
            "prioridad": None if fila is None else fila["prioridad"],
            "requiere_medico": None if fila is None else bool(fila["requiere_medico"]),
            "tiempo_objetivo_min": None if fila is None else int(fila["tiempo_objetivo_min"]),
            "dudoso": dudoso,
            "tipo_id_primera_llamada": primera.get("tipo_id"),
            "preguntas": preguntas if pregunto else [],
            "pregunto": pregunto,
            "razon": final.get("razon", ""),
            "llamadas": len(llamadas),
            "latencia_s": sum(c["latencia_s"] for c in llamadas),
            "coste_usd": sum(c["coste_usd"] for c in llamadas),
            "tokens_entrada": sum(c["tokens_entrada"] for c in llamadas),
            "tokens_cache_leidos": sum(c["tokens_cache_leidos"] for c in llamadas),
            "tokens_salida": sum(c["tokens_salida"] for c in llamadas),
        }


def _preguntar_en_consola(preguntas: list[str]) -> str:
    print("\nEl agente duda. Pregunte a quien llama:")
    for p in preguntas:
        print(f"  - {p}")
    return input("Respuesta: ")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Uso: python 2_2_triage/agente.py "relato del operador"')
    resultado = AgenteTriaje().triar(" ".join(sys.argv[1:]), responder=_preguntar_en_consola)
    print(json.dumps(resultado, ensure_ascii=False, indent=2, default=str))
