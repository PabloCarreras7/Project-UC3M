import os
import sys
from pathlib import Path

# Las pruebas no llaman a ningún servicio; agent.py solo exige que la clave exista.
os.environ.setdefault("ANTHROPIC_API_KEY", "sin-clave")
os.environ.setdefault("PINECONE_API_KEY", "sin-clave")
os.environ["LANGSMITH_TRACING"] = "false"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
