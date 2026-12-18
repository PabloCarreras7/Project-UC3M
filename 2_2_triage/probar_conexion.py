"""Comprueba qué modelos responden con tu clave antes de lanzar la evaluación.

Hace una petición mínima a cada modelo, sin reintentos, e imprime el resultado
o el mensaje de error completo del proveedor.

Uso:
    python 2_2_triage/probar_conexion.py
    python 2_2_triage/probar_conexion.py gemini-3.8-flash gemini-flash-latest
"""
import os
import sys
import time

from agente import COMPATIBLES, proveedor  # noqa: F401  (carga también el .env)

MODELOS = sys.argv[1:] or ["gemini-3.8-flash", "gemini-flash-latest", "gemini-3.5-flash",
                           "gemini-3.1-flash-lite"]

from openai import OpenAI  # noqa: E402

for modelo in MODELOS:
    url, clave = COMPATIBLES[proveedor(modelo)]
    if not os.environ.get(clave):
        sys.exit(f"Falta {clave} en el .env de la raíz del repo")
    cliente = OpenAI(base_url=url, api_key=os.environ[clave], max_retries=0, timeout=60)
    t0 = time.perf_counter()
    try:
        r = cliente.chat.completions.create(
            model=modelo, max_tokens=500,
            messages=[{"role": "user", "content": "Responde solo: hola"}])
        print(f"OK     {modelo:24s} {time.perf_counter() - t0:5.1f} s  -> {r.choices[0].message.content!r}")
    except Exception as e:  # queremos ver cualquier error tal cual
        codigo = getattr(e, "status_code", "")
        print(f"ERROR  {modelo:24s} {codigo} {str(e)[:300]}")
