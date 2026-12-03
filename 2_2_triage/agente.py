"""Agente de triaje del caso 2.2 (arquitectura A: una llamada al LLM).

El LLM solo elige el tipo de emergencia (tipo_id) a partir del relato.
La prioridad, si hace falta médico y el tiempo objetivo se leen del catálogo,
nunca los decide el modelo.

Si el modelo duda, propone hasta dos preguntas para el operador. Con la
respuesta de quien llama se vuelve a clasificar una vez. Si sigue la duda,
se elige el candidato más urgente y el resultado se marca como dudoso.

Proveedores (se elige por el nombre del modelo):
- gemini-*  Google Gemini, clave GEMINI_API_KEY (plan gratuito en Google AI Studio)
- claude-*  Anthropic, clave ANTHROPIC_API_KEY
- grok-*    xAI, clave XAI_API_KEY
Gemini y Grok se llaman con el SDK de OpenAI, porque sus APIs son compatibles.

Uso:
    python 2_2_triage/agente.py "Hombre de 60 años con dolor en el pecho"
    TRIAJE_MODELO=claude-sonnet-5-5 python 2_2_triage/agente.py "..."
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

# Flash-Lite: el que responde con el plan gratuito (los Flash grandes daban 503 por saturación).
MODELO = os.environ.get("TRIAJE_MODELO", "gemini-3.1-flash-lite")
MAX_PREGUNTAS = 2
REINTENTOS = 5  # ante límites del plan gratuito o saturación del servidor
ORDEN_PRIORIDAD = {"alta": 3, "media": 2, "baja": 1}

# USD por millón de tokens: entrada, salida, escritura de caché (5 min), lectura de caché.
# Fuente: https://platform.claude.com/docs/en/about-claude/pricing (diciembre de 2026).
PRECIOS = {
    "claude-opus-5-5": (4.00, 20.00, 5.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 2.50, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.125, 0.01),
}

# Proveedores con API compatible con OpenAI: dirección y variable de la clave.
COMPATIBLES = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY"),
    "grok": ("https://api.x.ai/v1", "XAI_API_KEY"),
}

# USD por millón de tokens del plan DE PAGO: entrada, salida (con razonamiento), lectura de caché.
# Con el plan gratuito de Gemini no se paga nada; este es el coste que tendría en producción.
# - Gemini 3.8 Flash: precio de lanzamiento hasta el 31/12/2026 (se duplica en 2027),
#   https://eesel.ai/blog/gemini-3-8-flash-pricing
# - Gemini 3.5 Flash y 3.1 Flash-Lite: https://ai.google.dev/gemini-api/docs/pricing
# - Grok: https://developer.puter.com/tutorials/grok-api-pricing/ (septiembre de 2026)
PRECIOS_COMPATIBLES = {
    "gemini-3.8-flash": (0.75, 3.75, 0.075),
    "gemini-3.5-flash": (1.50, 9.00, 0.15),
    "gemini-3.1-flash-lite": (0.25, 1.50, 0.025),
    "grok-4.3": (1.25, 2.50, 0.20),
    "grok-4.6": (2.00, 6.00, 0.50),
}

HERRAMIENTA = {
    "name": "clasificar_emergencia",
    "description": "Devuelve el tipo de emergencia del catálogo que corresponde al relato.",
    "input_schema": {
        "type": "object",
        "properties": {
            "tipo_id": {
                "type": "integer",
                "description": "tipo_id del catálogo. 0 solo si no es una emergencia sanitaria.",
            },
            "confianza": {"type": "string", "enum": ["alta", "media", "baja"]},
            "candidatos": {
                "type": "array",
                "items": {"type": "integer"},
                "description": "Otros tipo_id posibles si dudas. Vacío si la confianza es alta.",
            },
            "preguntas": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Como máximo dos preguntas cortas para que el operador se las haga "
                               "a quien llama. Solo si la confianza no es alta.",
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
- Si no es una emergencia sanitaria (trámites, ruidos, objetos perdidos, información), devuelve tipo_id 0.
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


def proveedor(modelo: str) -> str:
    for nombre in COMPATIBLES:
        if modelo.startswith(nombre):
            return nombre
    return "anthropic"


def coste_usd_compatible(modelo: str, uso) -> float:
    if modelo not in PRECIOS_COMPATIBLES:
        return float("nan")  # precio desconocido: añadidlo a PRECIOS_COMPATIBLES
    entrada, salida, lec_cache = PRECIOS_COMPATIBLES[modelo]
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
        self.proveedor = proveedor(modelo)
        url, clave = COMPATIBLES.get(self.proveedor, (None, "ANTHROPIC_API_KEY"))
        if cliente is None and not os.environ.get(clave):
            raise RuntimeError(f"Falta {clave} en el entorno o en el fichero .env")
        if cliente is not None:
            self.cliente = cliente
        elif url:
            from openai import OpenAI
            # Sin reintentos automáticos: los hace _llamar_compatible fuera del cronómetro,
            # para que las esperas por el límite del plan gratuito no cuenten como latencia.
            self.cliente = OpenAI(base_url=url, api_key=os.environ[clave], max_retries=0, timeout=90)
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
        if self.proveedor != "anthropic":
            return self._llamar_compatible(mensaje)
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
            "salida": self._normalizar(salida),
            "latencia_s": latencia,
            "coste_usd": coste_usd(self.modelo, r.usage),
            "tokens_entrada": r.usage.input_tokens
            + (r.usage.cache_creation_input_tokens or 0) + (r.usage.cache_read_input_tokens or 0),
            "tokens_cache_leidos": r.usage.cache_read_input_tokens or 0,
            "tokens_salida": r.usage.output_tokens,
        }

    def _llamar_compatible(self, mensaje: str) -> dict:
        extra = {}
        if self.proveedor == "gemini":
            # Gemini 3 siempre razona y esos tokens cuentan como salida: se pide el mínimo
            # y se deja margen para que no corte la respuesta.
            extra = {"reasoning_effort": "low"}
        import openai

        transitorios = (openai.RateLimitError, openai.InternalServerError,
                        openai.APITimeoutError, openai.APIConnectionError)
        for intento in range(REINTENTOS + 1):
            t0 = time.perf_counter()
            try:
                r = self.cliente.chat.completions.create(
                    model=self.modelo,
                    max_tokens=4000 if self.proveedor == "gemini" else 600,
                    messages=[{"role": "system", "content": self.sistema[0]["text"]},
                              {"role": "user", "content": mensaje}],
                    tools=[{"type": "function", "function": {
                        "name": HERRAMIENTA["name"],
                        "description": HERRAMIENTA["description"],
                        "parameters": HERRAMIENTA["input_schema"],
                    }}],
                    tool_choice={"type": "function", "function": {"name": HERRAMIENTA["name"]}},
                    **extra,
                )
                break
            except transitorios as e:
                if intento == REINTENTOS:
                    raise
                espera = 2 ** (intento + 1)  # 2, 4, 8, 16... segundos, fuera del cronómetro
                print(f"  aviso: {type(e).__name__}, reintento en {espera} s", flush=True)
                time.sleep(espera)
        # Latencia del intento que respondió; las esperas entre reintentos no cuentan.
        latencia = time.perf_counter() - t0
        msg = r.choices[0].message
        if msg.tool_calls:
            salida = json.loads(msg.tool_calls[0].function.arguments)
        else:
            # Por si el modelo responde con el JSON en el texto en vez de usar la herramienta.
            texto = (msg.content or "").strip().removeprefix("```json").removeprefix("```")
            salida = json.loads(texto.removesuffix("```").strip())
        detalles = getattr(r.usage, "prompt_tokens_details", None)
        leido = (getattr(detalles, "cached_tokens", 0) or 0) if detalles else 0
        return {
            "salida": self._normalizar(salida),
            "latencia_s": latencia,
            "coste_usd": coste_usd_compatible(self.modelo, r.usage),
            "reintentos": intento,
            "tokens_entrada": r.usage.prompt_tokens,
            "tokens_cache_leidos": leido,
            "tokens_salida": r.usage.completion_tokens,
        }

    @staticmethod
    def _normalizar(salida: dict) -> dict:
        if salida.get("tipo_id") in (0, "0"):
            salida["tipo_id"] = None
        salida["candidatos"] = [c for c in (salida.get("candidatos") or []) if c not in (0, None)][:3]
        salida["preguntas"] = list(salida.get("preguntas") or [])[:MAX_PREGUNTAS]
        salida.setdefault("confianza", "alta")
        return salida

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
            "reintentos": sum(c.get("reintentos", 0) for c in llamadas),
        }


def _preguntar_en_consola(preguntas: list[str]) -> str:
    print("\n  El agente necesita más datos. Pregunte a quien llama:")
    for p in preguntas:
        print(f"    - {p}")
    return input("\n  Respuesta de quien llama: ")


def tarjeta(res: dict) -> str:
    """Resultado legible para el operador (y para la demo)."""
    if res["tipo_id"] is None:
        return "\n  No es una emergencia sanitaria: no se activa ningún recurso.\n"
    lineas = [
        "",
        f"  TIPO        {res['tipo']} (tipo {res['tipo_id']})",
        f"  PRIORIDAD   {res['prioridad'].upper()}",
        f"  MÉDICO      {'Sí' if res['requiere_medico'] else 'No'}",
        f"  LLEGADA     en {res['tiempo_objetivo_min']} minutos como máximo",
        f"  MOTIVO      {res['razon']}",
    ]
    if res["dudoso"]:
        lineas.append("  AVISO       Clasificación dudosa: se ha elegido el tipo más urgente.")
    lineas.append(f"  ({res['latencia_s']:.1f} s)")
    return "\n".join(lineas) + "\n"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('Uso: python 2_2_triage/agente.py "relato del operador"  [--json]')
    argumentos = [a for a in sys.argv[1:] if a != "--json"]
    resultado = AgenteTriaje().triar(" ".join(argumentos), responder=_preguntar_en_consola)
    if "--json" in sys.argv:
        print(json.dumps(resultado, ensure_ascii=False, indent=2, default=str))
    else:
        print(tarjeta(resultado))
