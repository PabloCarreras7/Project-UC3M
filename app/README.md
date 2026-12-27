# Aplicación

Panel con los datos limpios y los resultados de los cinco casos, la consulta del caso 2.1 y el
triaje del caso 2.2 en una sola web.

```bash
cd app
npm install
npm run dev        # API en el puerto 8001 y web en http://localhost:5180
```

Necesita el entorno `ai-env/` de la raíz con `requirements.txt` instalado y el fichero `.env`
(claves de Anthropic y Pinecone para la consulta; el panel funciona sin ellas).

Las secciones están en la barra lateral, que se pliega a iconos:

| Grupo | Sección | Qué muestra |
|---|---|---|
| Análisis | Resumen | Cifras clave, mapa por distritos con bases y hospitales, mapa de calor por mes y hora y lista de distritos |
| | Emergencias | Categoría, prioridad, tipo, hospital, unidad y tiempo de respuesta |
| | Accidentes | Mapa de los partes de tráfico, tipo de colisión, carretera, mes y hora |
| Modelos | Volumen, Gravedad, Segmentación | Métricas, gráficos y conclusiones de los casos 1.1, 1.2 y 1.3 |
| | Agente de consulta, Agente de triaje | Evaluación del caso 2.1 y catálogo del caso 2.2 |
| Asistentes | Consulta | El agente del caso 2.1, con gráficos, mapas y las páginas citadas (`2_1_rag/api.py`, sin cambios) |
| | Triaje | El agente del caso 2.2, con sus preguntas a quien llama (`2_2_triage/agente.py`, sin cambios) |
| Datos | Datos limpios | La carpeta `data_clean/` con sus CSV: vista previa paginada y descarga |

Cada sección cabe en una pantalla, sin desplazamiento. Los filtros de distrito, mes, franja horaria
y categoría están en la cabecera de las secciones de análisis y se comparten entre ellas. También
se filtra pulsando un distrito del mapa (los demás se apagan), una celda de un mapa de calor, un
mes, una hora o un sector de los gráficos.

## Resultados de los casos

`servidor/resultados.json` reúne las métricas y conclusiones que enseña el panel. Se vuelve a
calcular con el modelo guardado del caso 1.1 y las salidas de los demás casos:

```bash
npm run resultados
```

## Triaje

Usa el modelo de `TRIAJE_MODELO`. Si no está definido, usa Gemini cuando hay `GEMINI_API_KEY` y,
si no, `claude-haiku-5-5` con `ANTHROPIC_API_KEY`.

## Despliegue

El `Dockerfile` de la raíz compila la web y la sirve con la API en un solo proceso, en el puerto
`PORT`. En Railway: `railway up` desde la raíz. Las claves no van en la imagen: se añaden como
variables del servicio (`ANTHROPIC_API_KEY`, `PINECONE_API_KEY`). Sin ellas funciona todo menos la
consulta y el triaje. Los PDF de procedimientos no se suben, así que las citas salen sin la página.

## Estructura

- `servidor/`: API con FastAPI. `datos.py` lee los CSV, `panel.py` calcula las cifras con los
  filtros, `triaje.py` lleva el triaje por pasos y `main.py` publica las rutas `/api`.
- `src/`: web con Vite, React y componentes de shadcn (`src/components/ui`). `App.tsx` es la
  barra lateral y la cabecera; hay una carpeta por grupo de secciones: `analisis/`, `modelos/`,
  `consulta/`, `triaje/` y `datos/`.
