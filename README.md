# Project-UC3M

Casos de uso con datos de emergencias del SAMUR de Madrid (proyecto con Bluetab).

## Estructura

- data/            datos originales (no modificar)
- data_clean/      datasets limpios (`<dataset>_clean.csv`)
- cleaning/        scripts que pasan de data/ a data_clean/
- 1_1_volume/      Predicción de volumen de emergencias
- 1_2_severity/    Clasificación de gravedad en accidentes
- 1_3_clustering/  Segmentación socio-sanitaria
- 2_1_rag/         Agente RAG sobre informes de accidentes y procedimientos médicos
- 2_2_triage/      Agente de clasificación de emergencias

## Instalación

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

Las claves de API (si hacen falta) van en un fichero .env local.
Este fichero no se sube a GitHub.


## Normas de trabajo

- Cada uno trabaja en su rama (ej. caso-2.2-limpieza).
- Nada entra en main sin pull request.
- Nunca subir claves ni el fichero .env.



## Accidentes — limpieza común (casos 1.2 y 2.1)

`data_viz/accidentes-analysis.ipynb` lee `data/accidentes.csv` y escribe `data_clean/accidentes_clean.csv` (1962 filas × 26 columnas, una por `numero_incidencia`). No modifica el original. Une las dos limpiezas que había (`1_2_severity/data_cleaning.ipynb` y `2_1_rag/pipeline.py`) y es la única entrada de `1_2_severity/feature_engineering.ipynb` y de `2_1_rag/embeddings.py`. El mismo notebook genera los gráficos de `data_viz/graficos_accidentes/`; `data_viz/diagrama_pipeline_accidentes.py` dibuja el diagrama del proceso (`00_pipeline_diagrama.png`).

Las dos limpiezas anteriores se conservan como referencia, pero sus salidas (`1_2_severity/data/accidentes_clean.csv` y `data/accidentes_clean.csv`) ya no las usa nadie.

### Decisiones de limpieza

**Duplicados.** 100 números de incidencia aparecen dos veces: es el mismo accidente. Se conserva la fila con más campos rellenos; si empatan, la de descripción más larga y, después, la anterior. Un `-1` cuenta como vacío. Si la fila conservada tiene un campo vacío y la descartada lo trae relleno, se copia ese valor (3 celdas). Las 45 discrepancias entre copias se registran.

**Se dejan como vienen.** `numero_incidencia`, `hora`, `localizacion`, `eje`, `descripcion` y `unidad_samur_id`. También `ubicacion` (`SUPERFICIE`, `TÚNEL`), `tipo_accidente` y `distrito`.

**Categóricas.** `(En blanco)`, `0`, `_` y el vacío pasan a nulo. El resto se unifica a una sola grafía: minúsculas, sin acentos ni puntuación. Si no hay un mapa, se usa la grafía más frecuente.

- `estado_firme`: `seco` y `seco y limpio` → `Seco y limpio`; `mojado` → `Mojado`; `humedo` → `Húmedo`. `Otros` se queda.
- `tipo_via`: `TRONCO`, `VIA DE SERVICIO`, `RAMAL`, `TRANSFER`, `TABLERO`, `TUNEL`.
- `carretera`: mayúsculas y sin guion. `M-607` y `M607` → `M607`. El vacío pasa a nulo.
- `tipo_colision`: de los 71 vacíos tras deduplicar, 68 se rellenan con el tipo que Claude infirió desde la descripción (`infer_tipo_colision` en `2_1_rag/pipeline.py`) y se marcan en `tipo_colision_inferido`. Los 3 sin descripción siguen vacíos. El notebook no llama a la API: lee `.cache/tipo_colision.json` y, si no existe (`.cache/` no se sube), los tipos que ya guarda `data_clean/accidentes_clean.csv`.
- `circulacion`: vacío, `0` y `_` → nulo. `FLUIDA`, `CONGESTIONADA` y `DENSA` se quedan.

**Recuentos.** Pasan a número. `-1` es un dato ausente y pasa a nulo (`vehiculos_implicados` y `heridos_leves`). Los 17 ceros de `vehiculos_implicados` se conservan. `motos_implicadas`, `pesados_implicados`, `heridos_graves` y `victimas_mortales` no traen `-1`.

**Columnas nuevas**

- `fecha`: se toma del `numero_incidencia` (`AAAAMMDD-…`), en formato `YYYY-MM-DD`. Corrige 42 fechas cuyo texto tenía día y mes invertidos o desplazados. `fecha_calendario` es la misma fecha como `datetime`.
- `hora_decimal`: la hora de `hora`, en horas + minutos/60 + segundos/3600.
- `grave`: 1 si `heridos_graves > 0` o `victimas_mortales > 0`. Un recuento ausente no cuenta como grave. Son 45 de 1962.
- `tipo_colision_inferido`: True en los 68 `tipo_colision` rellenados desde la descripción.
- `fuera_de_madrid`: True en los 50 partes de municipios vecinos (Móstoles, Alcorcón…).

## Caso 1.2 — Clasificación de gravedad



### Ingeniería de variables

`1_2_severity/feature_engineering.ipynb` lee `data_clean/accidentes_clean.csv`, construye las variables y después parte la tabla. Escribe `accidentes_train.csv`, `accidentes_test.csv` y `variable_dictionary.csv` en `1_2_severity/data/`.

**Columnas nuevas**

- `franja_horaria`: la hora en punto de `hora_decimal`. `noche` 22–5, `manana` 6–11, `tarde` 12–17, `tarde-noche` 18–21. `hora_decimal` se conserva también como número.
- `con_moto`: 1 si `motos_implicadas >= 1`. Un recuento ausente cuenta como 0.
- `con_pesado`: 1 si `pesados_implicados >= 1`. Un recuento ausente cuenta como 0.
- `carretera_grupo`: se quedan `M30`, `A2`, `M607`, `A5`, `A4`, `M11` y `A3`. Cualquier otra vía, incluido el vacío, pasa a `Other`.

**Entran tal como quedaron en la limpieza.** `tipo_colision`, `estado_firme`, `tipo_via`, `ubicacion`, `tipo_accidente`, `circulacion`, `distrito` y `vehiculos_implicados`.

**Salen de la tabla.** `heridos_graves` y `victimas_mortales` definen `grave`. `heridos_leves` es un desenlace. `descripcion` queda para la tarea 2.1. También se omiten `numero_incidencia`, `localizacion`, `eje`, `unidad_samur_id`, `fecha`, `hora`, `fecha_calendario`, `tipo_colision_inferido` y `fuera_de_madrid`. `motos_implicadas` y `pesados_implicados` quedan sustituidos por las dos banderas, y `carretera` por `carretera_grupo`.

**Partición.** 80/20 estratificada por `grave` (`random_state` 42). Train: 1569 filas, 36 graves (2,29 %). Test: 393 filas, 9 graves (2,29 %).

## Caso 1.3 — Segmentación socio-sanitaria

Agrupa los 21 distritos de Madrid según su perfil de riesgo y su contexto social, cruzando el socioeconómico con las activaciones del SAMUR.

`1_3_clustering/cruces_datasets.ipynb` cruza los datasets limpios y construye las tablas por distrito de `1_3_clustering/datos/` (una fila por distrito, con perfil social, demanda y oferta sanitaria). `1_3_clustering/segmentacion_final_distritos.ipynb` es el análisis definitivo: recorrido completo, modelo principal y comparaciones, con los gráficos en `graficos_cierre_9D/` y `graficos_recorrido_eda/`. Cada decisión está justificada en `1_3_clustering/README.md`.

## Caso 2.1 — Agente RAG

Consulta los informes de accidentes. No cuenta filas ni calcula medias: busca los partes que se parecen a la pregunta, los acota con filtros exactos sobre sus campos y responde solo con lo que ha recuperado.

Además indica cómo actuar ante un accidente así. Para eso busca en procedimientos médicos oficiales de la Comunidad de Madrid, indexados junto a los partes, y responde con pasos que citan el documento y la página de donde salen.

![Arquitectura del agente](2_1_rag/figuras/agente_langgraph.png)

### Qué se ha hecho

1. **Limpieza e índice de partes.** Las 1962 filas de `data_clean/accidentes_clean.csv` se codifican con un modelo local y se guardan en Pinecone, una por parte, con la fila completa como metadatos.
2. **Búsqueda con filtros.** `buscar_descripciones` recupera los partes más parecidos a la pregunta y los acota por distrito, carretera, fechas, gravedad y el resto de campos.
3. **Procedimientos médicos.** Se localizaron y descargaron seis PDF oficiales de la Comunidad de Madrid, se extrajo su texto, se partió en 3617 trozos y se indexó en el mismo índice, en un espacio de nombres aparte.
4. **Segunda herramienta.** `buscar_procedimientos` recupera los pasajes que dicen cómo actuar, con un parecido mínimo y un tope por documento.
5. **Respuesta con citas comprobadas.** El agente devuelve los partes y los pasos de actuación. Cada paso enlaza a la página del PDF de donde sale, y el servidor descarta cualquier paso cuya cita no venga de una búsqueda.
6. **Aplicación.** Una API en streaming y un frontend que muestran el razonamiento, las búsquedas en curso, la tabla de partes y los pasos con su fuente.

### Cómo funciona una pregunta

1. El frontend envía la pregunta a `POST /chat` y recibe la respuesta por partes (SSE).
2. El agente decide qué consultar. Si la pregunta trata de accidentes concretos, llama a `buscar_descripciones`. Si pide cómo actuar o describe un accidente, llama también a `buscar_procedimientos`, hasta tres veces, una por cada necesidad de atención (por ejemplo vía aérea, inmovilización y hemorragia).
3. Cada búsqueda codifica el texto con `Qwen/Qwen3-Embedding-0.6B` y consulta Pinecone: los partes en el espacio de nombres por defecto y los procedimientos en `procedimientos`.
4. El agente escribe un JSON con una nota, los incidentes y los pasos. En cada paso pone solo el texto y la referencia del pasaje (`summa-enfermeria#p0651#01`).
5. El servidor convierte cada referencia en documento, año, destinatario, página y enlace. Si la referencia no existe o no salió de una búsqueda de esa conversación, el paso se descarta y la nota lo dice.
6. El frontend pinta la tabla de incidentes y, debajo, la lista «Cómo actuar según los procedimientos», con un enlace que abre el PDF en la página citada.

Una pregunta que solo pide partes («¿Qué accidentes hubo en Tetuán en marzo?») no consulta los procedimientos, y una ajena a las dos fuentes («¿Cómo se cambia una rueda?») no hace ninguna búsqueda.

### Datos

El índice parte de `data_clean/accidentes_clean.csv`, la limpieza común descrita arriba. Se indexan las 1962 filas, una por parte. Los 102 partes sin descripción (1 grave) entran con el resumen de sus campos y el texto «Sin descripción».

`2_1_rag/pipeline.py` fue la primera limpieza del caso. Hoy solo se usa su función `infer_tipo_colision`, que rellena los `tipo_colision` vacíos: Claude Sonnet 4.6, a temperatura 0, recibe lotes de 15 partes (`numero_incidencia`, `tipo_accidente` y `descripcion`) y devuelve una de cinco etiquetas (alcance, lateral, frontal, mediana u Otro). El resultado se guarda en `.cache/tipo_colision.json`. Falta validar esas etiquetas con una muestra revisada a mano.

Cada vector lleva como metadatos la fila completa, con su tipo: los textos (`fecha`, `hora`, `localizacion`, `carretera`, `distrito`, `tipo_accidente`, `tipo_colision`…), los recuentos como enteros (vehículos, motos, pesados, heridos, víctimas mortales, `unidad_samur_id`) y las banderas `grave`, `tipo_colision_inferido`, `fuera_de_madrid` y `tiene_descripcion`. Los campos vacíos se omiten, porque Pinecone no admite nulos. `fecha_num` repite la fecha como entero `AAAAMMDD` para filtrar por rango. `fecha_calendario` no se sube: es igual a `fecha`. «Accidente grave» en el texto no equivale a `grave = 1` (54 partes lo escriben con `grave = 0`), así que esa pregunta se filtra por metadato.

### Arquitectura de embeddings

Cada parte es un solo vector. No se trocean: un informe cabe entero en el modelo. El texto que se codifica es un resumen de los campos con significado (tipo de accidente y de colisión, carretera, tipo de vía, túnel o superficie, distrito, vehículos, firme, circulación y heridos) seguido de la descripción. Los códigos y números sin significado para el modelo (`localizacion`, `eje`, `hora`, `unidad_samur_id`) van solo en los metadatos.

- Modelo local `Qwen/Qwen3-Embedding-0.6B`: 1024 dimensiones y similitud coseno.
- La pregunta lleva la instrucción de búsqueda del modelo. Los documentos se codifican sin esa instrucción.
- Los vectores están en Pinecone serverless (`aws`, `eu-west-1`), en el índice `accidentes-descripcion`.
- `embeddings.py` sube el índice una vez. Si ya hay partes, no lo repite (cuenta solo el espacio de nombres por defecto, no los procedimientos). `--force` lo rehace: el id de cada vector es el número de incidencia, así que cada parte sustituye al anterior.
- `tools.py` expone `buscar_descripciones`, que devuelve los partes más parecidos con la fila completa. Admite filtros exactos: distrito, carretera, tipo de accidente, tipo de colisión, ubicación, tipo de vía, firme, circulación, rango de fechas, solo graves, con heridos, con motos y con pesados. Los valores se comparan sin mayúsculas ni tildes; si uno no existe, la herramienta devuelve la lista válida.

### Procedimientos médicos

Los partes dicen qué ocurrió; los procedimientos, qué hacer. Se indexan seis documentos públicos de la Comunidad de Madrid, listados en `2_1_rag/fuentes_procedimientos/fuentes.json` con su título, organismo, año, destinatario, URL y `sha256`:

| Documento | Año | Destinatario | Páginas | Trozos |
|---|---|---|---|---|
| Manual y Procedimientos de Enfermería SUMMA 112 | 2015 | personal sanitario | 1334 | 2607 |
| Manual de Ventilación en Urgencias y Emergencias Extrahospitalarias (2.ª edición) | 2026 | personal sanitario | 561 | 712 |
| Plan de Atención a los Pacientes con Ictus en la Comunidad de Madrid | 2021 | personal sanitario | 142 | 150 |
| Código Infarto Madrid | 2013 | personal sanitario | 36 | 75 |
| Guía práctica de primeros auxilios para padres y madres | 2017 | población general | 47 | 37 |
| Guía para la prevención de accidentes en centros escolares | 2008 | población general | 35 | 36 |

Solo entran documentos de la Comunidad de Madrid con texto extraíble. Quedan fuera el manual de SAMUR-Protección Civil (es del Ayuntamiento y declara derechos reservados), dos guías del IRSST que están cifradas (BVCM051452 y BVCM051497) y dos documentos que son solo imagen y pedirían OCR (BVCM050486 y el folleto de incendios de ASEM112). Las páginas de origen no declaran licencia de reutilización, así que los PDF no se suben al repositorio: `procedimientos.py descargar` los baja a `2_1_rag/fuentes_procedimientos/pdf/`, que está en `.gitignore`, y comprueba el `sha256`. El año de la guía de centros escolares es el de creación del PDF; el documento no lo indica.

`2_1_rag/procedimientos.py` hace todo el recorrido:

- **Extracción** con PyMuPDF, página a página. Se quitan las cabeceras y pies (líneas del margen repetidas en varias páginas), los números de página, las páginas de índice y las partes que casarían con cualquier búsqueda sin decir cómo actuar: portada, autores, prólogo, índices de capítulo y bibliografía.
- **Secciones**. Un título es una línea al menos un 15 % mayor que el cuerpo del texto, o un 5 % mayor y en negrita. La etiqueta de cada sección combina el índice del PDF con ese título. El manual del SUMMA solo trae en su índice los nueve módulos, así que el capítulo se toma de la cabecera de la página («4.5 Traumatismo craneoencefálico y facial»).
- **Trozos** de 1200 caracteres con 150 de solape, sin cruzar de capítulo. Las secciones cortas del mismo capítulo se juntan en un trozo, de modo que en las guías breves «cómo reconocerlo» y «qué hacer» quedan en el mismo vector. El texto que se codifica empieza por el título del documento, el año y la sección.
- **Índice**. Los 3617 trozos van al mismo índice de Pinecone que los partes, en el espacio de nombres `procedimientos`; los partes siguen en el espacio por defecto y no se recodifican. El id de cada trozo es `documento#pPPPP#NN` (página del PDF donde empieza y orden dentro de ella) y sirve de referencia para citarlo. Los metadatos son `doc_id`, `titulo`, `anio`, `audiencia`, `pagina`, `pagina_fin` y `seccion`. La URL no se guarda en el vector: se lee de `fuentes.json`, así que si cambia no hay que reindexar.
- La indexación se puede interrumpir: sin `--force` sube solo los trozos que faltan. Con `--force` rehace el documento y borra los trozos que ya no existan.

Las páginas que se citan son las del PDF, no las impresas en el documento, para que el enlace `…pdf#page=N` abra el sitio exacto.

`tools.py` expone `buscar_procedimientos(situacion, k, documento)`. Pide 30 candidatos, descarta los que no llegan a un parecido mínimo (coseno 0,57 por defecto, `PROCEDIMIENTOS_UMBRAL`) y devuelve como mucho dos por documento, para que los dos manuales grandes, que suman el 92 % de los trozos, no tapen a las guías breves. Con `documento` se busca en uno solo y sin ese tope.

El mínimo sale de una prueba pequeña: en diez consultas clínicas (trauma, quemaduras, ictus, infarto, múltiples víctimas) los cinco primeros pasajes puntuaron entre 0,61 y 0,80; en diez ajenas (una receta, el carné de conducir, un vertido de aceite) el mejor pasaje quedó entre 0,24 y 0,54. Son veinte consultas: falta validarlo con más.

PyMuPDF tiene licencia AGPL. Solo lo importa `procedimientos.py` al extraer; la API y el agente no lo cargan.

### Agente

`agent.py` usa Deep Agents (`create_deep_agent`) con Claude Opus 5.5. El grafo compilado es `__start__ → PatchToolCalls → model ⇄ tools → __end__`; las herramientas de consulta son `buscar_descripciones` y `buscar_procedimientos` (Deep Agents añade además sus herramientas de ficheros y `task`, que este caso no usa). `MemorySaver` guarda el historial por `thread_id`. `diagrama_agente.py` dibuja el grafo en `figuras/agente_langgraph.png`.

El agente consulta los procedimientos solo cuando la pregunta pide cómo actuar o describe un accidente. Si parte de unos partes, los recupera primero y describe la situación con vocabulario clínico, porque las descripciones de los partes («SEÑALIZAR ACCIDENTE POR ALCANCE…») no se parecen al texto de un manual.

La respuesta final es un JSON con una nota, los incidentes (número, distrito, fecha y qué ocurrió) y los pasos de actuación. El modelo solo escribe cada paso y la referencia del pasaje; `parse_answer` convierte la referencia en documento, año, destinatario, página y enlace, y descarta los pasos cuya referencia no exista o no haya salido de una búsqueda de esa conversación. Así una cita inventada no llega a la pantalla.

`api.py` publica ese turno en `POST /chat` con FastAPI, en streaming. El frontend de `2_1_rag/frontend` muestra la cadena de pensamiento, qué herramienta se está consultando, la tabla de incidentes y los pasos con su fuente enlazada.

Los pasos reproducen lo que dicen los documentos, algunos antiguos (el manual del SUMMA es de 2015 y el Código Infarto de 2013) y casi todos escritos para personal sanitario: por eso cada paso muestra el año y el destinatario. No sustituyen a un profesional.

### Pruebas

Preguntas lanzadas contra el agente completo. Las respuestas cambian algo de una ejecución a otra; estos son los resultados de una.

| Pregunta | Búsquedas | Resultado |
|---|---|---|
| ¿Cómo actuar ante un motorista herido grave tras una colisión en la M-30? | 1 de partes, 3 de procedimientos | 5 partes y 6 pasos del manual del SUMMA (págs. 538, 650 y 651: valoración, movilización en bloque y retirada del casco) |
| Un niño se ha quemado en un accidente, ¿qué hago? | procedimientos | 8 pasos de la guía de primeros auxilios (págs. 30 y 32) |
| El conductor tenía la cara caída y no podía hablar antes de chocar, ¿cómo hay que actuar? | procedimientos | 7 pasos del Plan Ictus (págs. 21, 22 y 108) y del manual del SUMMA (págs. 79, 80 y 806) |
| Busca un atropello grave y dime cómo habría que actuar con la víctima | partes y procedimientos | 1 parte y 6 pasos |
| ¿Qué accidentes hubo en Tetuán en marzo? | 1 de partes | 16 partes, sin pasos |
| ¿Cómo se cambia una rueda? | ninguna | explica que las fuentes no lo cubren |

Tres de las páginas citadas (538, 650 y 651 del manual del SUMMA) se cotejaron a mano con el PDF y dicen lo que dice el paso.

Pendiente: validar el parecido mínimo con más de veinte consultas y revisar a mano una muestra más amplia de citas.

### Cómo ejecutarlo

Desde `2_1_rag`, con el entorno activo y las claves en `.env` (`data_clean/accidentes_clean.csv` ya está en el repositorio; para regenerarlo, ejecuta `data_viz/accidentes-analysis.ipynb`):

```
python embeddings.py
python procedimientos.py descargar
python procedimientos.py indexar
python -m uvicorn api:app --port 8000
```

La indexación de los procedimientos codifica 3617 trozos con el modelo local y tarda en torno a media hora. `python procedimientos.py estado` muestra cuántos vectores hay en cada espacio de nombres. Sin claves se puede revisar la extracción con `python procedimientos.py inspeccionar summa-enfermeria` y el troceado con `python procedimientos.py trocear primeros-auxilios --muestra 3 --comprobar`.

En otra terminal:

```
cd 2_1_rag/frontend
npm install
npm run dev
```

La aplicación queda en `http://localhost:5173`; el frontend reenvía `/chat` a la API del puerto 8000.

Claves: `ANTHROPIC_API_KEY` y `PINECONE_API_KEY`. Opcionales: `PINECONE_INDEX`, `PINECONE_CLOUD`, `PINECONE_REGION` y `PROCEDIMIENTOS_UMBRAL`.

## Caso 2.2 — Agente de clasificación de emergencias

`cleaning/limpieza_tipos_emergencia.py` lee `data/tipos_emergencia.csv` y escribe `data_clean/tipos_emergencia_clean.csv`. No modifica el original. De 33 filas salen 42 tipos.

### Decisiones de limpieza

**Duplicados.** Los ids 100, 101 y 102 repiten los ids 1, 5 y 29 con otra grafía. Se fusionan, como indicó Bluetab, y salen del dataset limpio.

**Se dejan como vienen.** Las 6 columnas originales (`tipo_id`, `codigo`, `categoria`, `requiere_medico`, `tiempo_respuesta_objetivo_min` y `prioridad_base`), aunque traigan grafías mezcladas (`ALTA`, `Si`, `0`) o categorías incoherentes. Las versiones corregidas van en columnas nuevas.

**Columnas nuevas**

- `categoria_correcta`: Médica, Trauma, Psiquiátrica, Intoxicación, Violencia/Social u Otros. Las categorías originales no tenían relación con el tipo (accidente de bicicleta → Intoxicación) y se reasignan todas por criterio clínico. Violencia/Social es nueva.
- `requiere_medico_correcto`: True si el cuadro puede necesitar valoración o intervención médica. False si lo habitual es soporte básico o no hay componente clínico urgente.
- `prioridad_base_correcta`: `alta`, `media` o `baja`, en minúsculas. `alta` es la urgencia máxima.
- `tiempo_respuesta_objetivo_min_correcto`: escala por urgencia. 6 min riesgo vital inmediato, 8 alta, 10–12 media, 15 media-baja, 20 baja y 30 programado.

**Criterio de urgencia y espera.** La urgencia depende del riesgo para la vida y de lo rápido que puede empeorar el paciente sin atención, no de lo frecuente que sea el tipo.

- `alta`: riesgo vital inmediato o potencial (parada cardiorrespiratoria, anafilaxia, inconsciente sin causa, accidentes de alta energía, hemorragia grave). Objetivo de 6 min si el riesgo es inmediato y de 8 si es potencial.
- `media`: hace falta valoración sanitaria, pero el cuadro rara vez es mortal de inmediato (heridas, caídas, estado etílico, violencia de género, agresión sexual). Objetivo de 10–12 min, y 15 si además no hay riesgo vital.
- `baja`: sin riesgo vital, la atención puede esperar o está programada (patología digestiva, psicosomática, certificación psiquiátrica, orden médica). Objetivo de 20 min, y 30 si es un acto programado.
- `requiere_medico_correcto` es True cuando el cuadro puede necesitar intervención médica y False cuando basta el soporte básico (caída, monopatín, bicicleta).

Los valores originales no seguían ninguna lógica: la parada cardiorrespiratoria tenía 11 min y la patología digestiva, prioridad alta con 12 min. Se aplica la misma escala a los 30 tipos originales y a los nuevos para que sean comparables entre sí.

**Tipos nuevos.** Son 12 tipos que aparecen en `activaciones` y no estaban en el catálogo (ids 31–42). Sus columnas originales quedan vacías.

- Urgencia alta: entra siempre, aunque tenga una sola observación.
- Urgencia media o baja: solo si representa al menos el 0,1 % de las activaciones.
- Si dos tipos tienen los mismos valores y el mismo tipo de relato, se unen: más tipos confunden más al agente. Autobús, tren, avión y explosión → "Accidente o suceso grave con múltiples víctimas". Infarto → patología cardiovascular, arrollamiento de tren → atropello, arma de fuego → arma blanca, intoxicación por fármacos → sobredosis.
- Un tipo que absorbe a otros toma la espera más exigente de sus miembros.

**Fuera de catálogo.** Los códigos de recursos enviados (`1 SVB`), las instituciones (`Policía nacional`), los servicios administrativos o de apoyo, los lugares y los registros sin dato no son un tipo de emergencia. El agente los trata como "fuera de catálogo". Con el catálogo limpio, el 96,3 % de las activaciones queda asignado a un tipo (antes, el 92,0 %).

**Límite.** Los valores `_correcto/a` son criterio clínico, no salen de los datos: en `activaciones` la prioridad y el tiempo real hasta la intervención son casi iguales para todos los tipos. Pendiente de validar con Bluetab.

### Agente

El LLM clasifica el `tipo_id` a partir del relato de la emergencia. La categoría, `requiere_medico`, el tiempo objetivo y la prioridad se leen del catálogo limpio. Si el relato no encaja, responde "no está claro" o "fuera de catálogo". En desarrollo.

### Cómo ejecutarlo

Desde `cleaning`, con el entorno activo y la carpeta `data_clean` creada:

```
python limpieza_tipos_emergencia.py
```
