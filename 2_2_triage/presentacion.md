# Caso 2.2 — Propuesta tecnológica

Resumen de la presentación para Bluetab: una slide por decisión. Actualizado con
los consejos de Bluetab en la reunión anterior.

| Decisión | Elegido | Abierto |
|---|---|---|
| Partir el texto | Una fila por tipo en el catálogo, con descripción, señales clave y ejemplos | — |
| Dónde vive el catálogo | CSV con una columna de ejemplos (consejo de Bluetab), entero en el prompt | — |
| Arquitectura | A: una llamada al LLM. Se compara con una referencia sin LLM (vecino más cercano) | Qué modelo (Sonnet o Haiku) |
| Relato ambiguo | El agente propone hasta dos preguntas al operador (consejo de Bluetab). Si sigue la duda, el tipo más urgente marcado como dudoso | — |
| Datos sintéticos | Basados en el Manual de Procedimientos de SAMUR-PC, con la fuente en cada fila; ejemplos y evaluación separados | — |
| Métricas | Infra-triaje, coste y latencia (consejo de Bluetab) | — |

**Idea general:** el LLM elige el `tipo_id` del relato. Si duda, propone preguntas al operador. La prioridad, el médico y el tiempo objetivo salen del catálogo limpio.

La implementación está en `README.md` de esta carpeta.
