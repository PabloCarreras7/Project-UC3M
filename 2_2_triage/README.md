# Caso 2.2 — Agente de triaje

El operador escribe lo que cuenta quien llama y el agente devuelve el tipo de
emergencia del catálogo (`tipo_id`). La prioridad, si hace falta médico y el
tiempo objetivo **no los decide el LLM**: se leen del catálogo limpio con ese
`tipo_id`. Así el modelo solo puede equivocarse en el tipo, nunca inventarse
una urgencia.

## Cómo funciona (arquitectura A: una llamada)

1. **Prompt.** Instrucciones y el catálogo entero (`datos/catalogo_agente.csv`).
   El catálogo va en la caché de prompts: a partir de la segunda llamada cuesta
   y tarda menos.
2. **Una llamada al LLM** con salida estructurada: `tipo_id`, `confianza`,
   `candidatos`, `preguntas` (máximo 2) y `razon`.
3. **Validación.** Si el `tipo_id` no existe en el catálogo, se repite la
   llamada una vez.
4. **Si duda**, el agente propone hasta dos preguntas al operador, que se las
   hace a quien llama. Con la respuesta se clasifica otra vez.
5. **Si sigue dudando**, se elige el candidato más urgente y el resultado se
   marca como `dudoso`. Es preferible sobre-triar a infra-triar.
6. **Enriquecimiento desde el catálogo:** prioridad, médico y tiempo objetivo.

Ejemplo:

```
python 2_2_triage/agente.py "Hombre tirado en el suelo de la calle, no sabemos qué le pasa"

El agente duda. Pregunte a quien llama:
  - ¿Respira con normalidad?
  - ¿Responde si le habla?
Respuesta: No respira y está morado
→ tipo 23 Parada Cardiorespiratoria · prioridad alta · con médico · 6 min
```

(El texto de las preguntas lo genera el modelo; aquí es ilustrativo.)

## Datos

| Fichero | Qué es |
|---|---|
| `datos/catalogo_agente.csv` | Los 39 tipos del catálogo limpio con `descripcion`, `senales_clave`, `ejemplos` (3 por tipo, separados por `\|`) y `fuente`. Prioridad, médico y tiempo salen de las columnas `_correcta` de `data_clean/tipos_emergencia_clean.csv`. |
| `datos/relatos_evaluacion.csv` | 141 relatos para evaluar: 117 claros (3 por tipo), 16 ambiguos y 8 que no son emergencias. Ninguno coincide con los ejemplos del catálogo. |

**De dónde salen los relatos.** No hay relatos reales públicos de llamadas al
SAMUR (son datos sanitarios protegidos). Por eso los relatos son sintéticos,
escritos a partir de los signos y preguntas del
[Manual de Procedimientos de SAMUR-Protección Civil](https://www.madrid.es/ficheros/SAMUR/).
Cada fila enlaza la página del manual en la que se basa. Las páginas de la
Central de Comunicaciones son la base principal: gestión de llamadas (122),
recomendaciones generales (124) y recomendaciones específicas para PCR, OVACE,
síndrome coronario, ictus, convulsiones, hemorragia, parto y politrauma
(125_01 a 125_08). De ahí salen también las preguntas tipo que usa el agente,
como «¿Respira como usted?».

En los **ambiguos** falta un dato que cambia el tipo (por ejemplo, «hombre
tirado en el suelo» puede ser una parada o una intoxicación etílica). La
columna `respuesta_alertante` guarda lo que contestaría quien llama; la
evaluación la usa para simular al operador.

## Evaluación

Las tres métricas que pidió Bluetab:

- **Infra-triaje:** la prioridad asignada es menor que la correcta. Se da sobre
  todas las emergencias y sobre las de prioridad alta. Si el agente dice que no
  es una emergencia y sí lo era, cuenta como infra-triaje.
- **Coste** por relato y por cada 1.000 relatos, con los precios oficiales de
  la API (en `agente.py`).
- **Latencia** por relato, media y percentil 95, sumando la segunda llamada si
  el agente pregunta.

Como contexto se dan también el acierto del tipo, el sobre-triaje, cuántas
veces pregunta y si acierta más después de preguntar.

**Referencia sin LLM** (`sin_llm.py`): vecino más cercano con TF-IDF sobre los
ejemplos del catálogo. No pregunta y no cuesta nada. Sirve para medir cuánto
aporta el LLM.

### Resultados

| Método | Infra-triaje | Infra-triaje en alta | Acierto tipo | Fuera de catálogo detectados | Latencia media | Coste / 1.000 relatos |
|---|---|---|---|---|---|---|
| Sin LLM | 8,3 % (11) | 12,8 % | 61,7 % | 0/8 | 0,001 s | 0 $ |
| LLM (Sonnet 5.5) | pendiente | | | | | |
| LLM (Haiku 5.5) | pendiente | | | | | |
| LLM (Grok) | pendiente | | | | | |

La referencia sin LLM falla en lo que más importa: confunde un ictus con una
intoxicación etílica, un atropello con una caída o un parto en curso con una
caída casual, y no reconoce ninguno de los relatos que no son emergencias. Es
el listón que el agente tiene que superar.

## Cómo ejecutarlo

```
pip install -r requirements.txt
python 2_2_triage/test_agente.py                     # pruebas, sin API
python 2_2_triage/evaluar.py --metodo sin_llm        # referencia, sin API
python 2_2_triage/evaluar.py --metodo llm            # agente (Sonnet 5.5 por defecto)
python 2_2_triage/evaluar.py --metodo llm --modelo claude-haiku-5-5
python 2_2_triage/evaluar.py --metodo llm --modelo grok-4.3
python 2_2_triage/evaluar.py --metodo llm --limite 20   # prueba corta
```

El agente funciona con Claude o con Grok (xAI); el proveedor se elige por el
nombre del modelo. Las claves van en el `.env` de la raíz:

- Claude: `ANTHROPIC_API_KEY`, igual que el caso 2.1.
- Grok: `XAI_API_KEY`, y `--modelo grok-4.3` (o el modelo que aparezca en la
  consola de xAI). La API de Grok es aparte de la suscripción al chat de Grok.
  Comprobad el nombre del modelo y su precio en la consola y, si no está en
  `PRECIOS_GROK` de `agente.py`, añadidlo; si no, el coste sale vacío. Cada evaluación escribe en `resultados/` las predicciones relato a
relato, sus métricas y una fila en `resultados/resumen.csv`.

## Ficheros

- `agente.py`: el agente (clase `AgenteTriaje`, método `triar`).
- `sin_llm.py`: referencia sin LLM.
- `evaluar.py`: evaluación y métricas.
- `test_agente.py`: pruebas con un cliente simulado, sin gastar API.
- `presentacion.md`: decisiones de la propuesta tecnológica.
