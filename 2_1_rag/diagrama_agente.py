"""Diagrama del agente RAG actual (agent.py, juez.py, tools.py, api.py, procedimientos.py).

La estructura del grafo es la que devuelve agent.get_graph() con deepagents 0.7:
__start__ -> PatchToolCallsMiddleware.before_agent -> model <-> tools -> __end__.
Si cambia el agente, actualiza el diagrama y vuelve a ejecutar:

    python 2_1_rag/diagrama_agente.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

OUT = Path(__file__).resolve().parent / "figuras" / "agente_langgraph.png"

INK = "#1f2328"
MUTED = "#59636e"
LINE = "#c4cad1"
GRAPH_FILL, GRAPH_EDGE = "#e8f1fc", "#2a78d6"
TOOL_FILL, TOOL_EDGE = "#fdeee7", "#eb6834"
DATA_FILL, DATA_EDGE = "#e3f5ee", "#1baf7a"
IO_FILL = "#eef0f2"


def box(ax, x, y, w, h, title, detail="", fill=IO_FILL, edge=LINE, lw=1.3, round_=0.12, title_size=10):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={round_}",
                                fc=fill, ec=edge, lw=lw))
    if detail:
        ax.text(x + w / 2, y + h - 0.26, title, ha="center", va="center", fontsize=title_size,
                weight="bold", color=INK)
        ax.text(x + w / 2, y + h - 0.46, detail, ha="center", va="top", fontsize=7.8,
                color=MUTED, linespacing=1.35)
    else:
        ax.text(x + w / 2, y + h / 2, title, ha="center", va="center", fontsize=title_size,
                weight="bold", color=INK)


def arrow(ax, a, b, text="", dashed=False, rad=0.0, text_xy=None, color=MUTED):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=13, color=color, lw=1.3,
                                 linestyle=(0, (4, 3)) if dashed else "-",
                                 connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2))
    if text:
        x, y = text_xy or ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        ax.text(x, y, text, fontsize=7.8, color=MUTED, ha="center", va="center",
                bbox=dict(fc="white", ec="none", pad=1.2))


def main():
    fig, ax = plt.subplots(figsize=(11, 8.6))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 8.6)
    ax.axis("off")

    # Entrada
    box(ax, 0.3, 7.35, 2.9, 0.8, "Frontend React", "POST /chat · pregunta + thread_id")
    box(ax, 3.9, 7.35, 3.1, 0.8, "FastAPI · api.py", "stream_turn() → eventos SSE")
    arrow(ax, (3.2, 7.75), (3.9, 7.75))

    # Grafo LangGraph (incluye el nodo tools)
    ax.add_patch(FancyBboxPatch((0.3, 2.75), 10.4, 4.15, boxstyle="round,pad=0,rounding_size=0.15",
                                fc="white", ec=GRAPH_EDGE, lw=1.2, linestyle=(0, (5, 3))))
    ax.text(0.5, 6.62, "Grafo LangGraph · create_deep_agent (deepagents)", fontsize=10.5,
            weight="bold", color=GRAPH_EDGE)
    ax.text(0.5, 6.36, "checkpointer MemorySaver: el historial se guarda por thread_id",
            fontsize=7.8, color=MUTED)

    box(ax, 2.55, 5.7, 2.2, 0.45, "__start__", fill="white", edge=LINE, round_=0.22)
    box(ax, 1.75, 4.85, 3.8, 0.65, "PatchToolCalls · before_agent",
        "repara llamadas a herramientas sin respuesta", fill=GRAPH_FILL, edge=GRAPH_EDGE)
    box(ax, 1.75, 3.55, 3.8, 1.1, "model", "Claude Opus 5.5 · adaptive thinking, effort medium\n"
        "system prompt: filtros exactos, cifras solo de\nherramientas, cada paso con su ref; JSON",
        fill=GRAPH_FILL, edge=GRAPH_EDGE, lw=1.8, title_size=11)
    box(ax, 2.55, 2.9, 2.2, 0.42, "__end__", fill="#d8d2fd", edge=LINE, round_=0.2)

    arrow(ax, (5.45, 7.35), (4.75, 5.95))
    arrow(ax, (3.65, 5.7), (3.65, 5.5))
    arrow(ax, (3.65, 4.85), (3.65, 4.65))
    arrow(ax, (3.65, 3.55), (3.65, 3.32), dashed=True)
    ax.text(3.85, 3.44, "sin más llamadas", fontsize=7.5, color=MUTED, va="center")
    arrow(ax, (1.75, 3.8), (1.75, 4.4), dashed=True, rad=-1.6)
    ax.text(0.4, 4.1, "salto de\nmiddleware", fontsize=7.2, color=MUTED, va="center")

    box(ax, 7.0, 3.45, 3.5, 1.75, "tools", "buscar_descripciones · partes parecidos\n"
        "contar_partes · listar_partes: exactas, con pandas\n"
        "buscar_procedimientos · pasajes con su ref\n"
        "calcular · cuentas con la fórmula del pasaje", fill=TOOL_FILL, edge=TOOL_EDGE, lw=1.6,
        title_size=11)
    arrow(ax, (5.55, 4.4), (7.0, 4.75), text="tool call", dashed=True, text_xy=(6.27, 4.85))
    arrow(ax, (7.0, 3.85), (5.55, 3.85), text="resultados", dashed=True, text_xy=(6.27, 3.7))

    # Recuperación (fuera del grafo): un índice, dos espacios de nombres
    box(ax, 6.0, 1.5, 4.5, 1.05, "Pinecone · índice accidentes-descripcion",
        "espacio por defecto: 1.962 partes\n"
        "espacio «procedimientos»: 3.617 trozos de 6 documentos\n"
        "Qwen3-Embedding-0.6B (1024 d)", fill=DATA_FILL, edge=DATA_EDGE, title_size=9.4)
    arrow(ax, (8.75, 3.45), (8.75, 2.55), text="búsqueda por parecido + filtro", text_xy=(8.75, 3.0))
    box(ax, 6.0, 0.1, 2.15, 1.05, "accidentes_clean.csv",
        "embeddings.py\nun vector por parte:\nresumen + descripción",
        fill="white", edge=DATA_EDGE, title_size=8.8)
    box(ax, 8.35, 0.1, 2.15, 1.05, "PDF Comunidad de Madrid",
        "procedimientos.py\ndescarga, secciones y\ntrozos de 1.200 caracteres",
        fill="white", edge=DATA_EDGE, title_size=8.8)
    arrow(ax, (7.07, 1.15), (7.07, 1.5))
    arrow(ax, (9.42, 1.15), (9.42, 1.5))
    ax.text(8.25, 1.32, "indexación", fontsize=7.8, color=MUTED, ha="center", va="center")

    # Revisión y salida
    box(ax, 0.3, 1.3, 5.3, 1.1, "Juez · juez.py", "Claude Opus 5.5 · compara la respuesta con la evidencia\n"
        "puede usar leer_pasaje y contar_partes · devuelve problemas",
        fill=GRAPH_FILL, edge=GRAPH_EDGE, lw=1.8)
    arrow(ax, (3.65, 2.9), (3.65, 2.4), text="normalizar(): refs, partes y cálculos", text_xy=(3.65, 2.6))
    arrow(ax, (0.75, 2.4), (1.75, 3.6), dashed=True, rad=-0.25)
    ax.text(1.45, 3.02, "problema grave:\nuna corrección", fontsize=7.5, color=MUTED, va="center")
    box(ax, 0.3, 0.1, 5.3, 0.85, "Respuesta",
        "nota, tabla, partes, pasos citados, cálculos y juicio\n"
        "lo que sigue siendo grave tras corregir se retira", fill=IO_FILL, edge=LINE)
    arrow(ax, (3.65, 1.3), (3.65, 0.95))

    ax.set_title("Agente RAG actual (2_1_rag/agent.py)", fontsize=13, weight="bold", color=INK,
                 loc="left", x=0.02)
    fig.tight_layout()
    OUT.parent.mkdir(exist_ok=True)
    fig.savefig(OUT, dpi=200, bbox_inches="tight", facecolor="white")
    print(OUT)


if __name__ == "__main__":
    main()
