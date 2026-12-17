"""Mide buscar_procedimientos con consultas etiquetadas. No usa ningún modelo de pago.

    python evaluacion/evaluar_busqueda.py
"""

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import buscar_procedimientos

CONSULTAS = json.loads(
    (Path(__file__).parent / "consultas_procedimientos.json").read_text(encoding="utf-8")
)


def pasajes(consulta: str) -> list[str]:
    salida = buscar_procedimientos(consulta)
    return re.split(r"\n\n(?=\[[a-z0-9-]+#p\d{4}#)", salida) if salida.startswith("[") else []


def main() -> None:
    aciertos, inversos, pertinentes, fallos = 0, 0.0, 0, []
    for caso in CONSULTAS["clinicas"]:
        marcas = [
            bool(re.search(caso["pertinente"], texto, re.I | re.S))
            for texto in pasajes(caso["consulta"])
        ]
        pertinentes += sum(marcas)
        if any(marcas):
            aciertos += 1
            inversos += 1 / (marcas.index(True) + 1)
        else:
            fallos.append(caso["consulta"])
    total = len(CONSULTAS["clinicas"])
    coladas = [consulta for consulta in CONSULTAS["ajenas"] if pasajes(consulta)]
    print(f"Consultas clínicas con algún pasaje pertinente: {aciertos}/{total}")
    print(f"MRR: {inversos / total:.2f} · pasajes pertinentes por consulta: {pertinentes / total:.2f}")
    print(f"Sin acierto: {fallos or 'ninguna'}")
    print(f"Consultas ajenas que devuelven algo: {len(coladas)}/{len(CONSULTAS['ajenas'])} {coladas or ''}")


if __name__ == "__main__":
    main()
