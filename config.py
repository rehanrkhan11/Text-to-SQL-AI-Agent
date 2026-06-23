"""
config.py
---------
Centralised configuration loaded from environment variables.
Copy `.env.example` to `.env` and fill in your values before running.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── Database ──────────────────────────────────────────────────────────────────
DB_USER: str = os.getenv("DB_USER", "root")
DB_PASSWORD: str = os.getenv("DB_PASSWORD", "")
DB_HOST: str = os.getenv("DB_HOST", "localhost")
DB_PORT: str = os.getenv("DB_PORT", "3306")
DB_NAME: str = os.getenv("DB_NAME", "company_db")

from urllib.parse import quote_plus
DATABASE_URL: str = (
    f"mysql+pymysql://{DB_USER}:{quote_plus(DB_PASSWORD)}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
)

# ── Ollama (local, free, no API key needed) ───────────────────────────────────
OLLAMA_BASE_URL: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
# Recommended models for Text-to-SQL (best → lightest):
#   codellama        — great SQL + code understanding, needs ~8 GB RAM
#   llama3.1         — excellent general reasoning, needs ~8 GB RAM
#   llama3.2         — fast, needs ~4 GB RAM  ← good default
#   mistral          — fast and capable, needs ~4 GB RAM
#   phi3             — very light, needs ~2 GB RAM (weaker SQL)
OLLAMA_MODEL: str = os.getenv("OLLAMA_MODEL", "llama3.2")

# ── Agent behaviour ───────────────────────────────────────────────────────────
MAX_HISTORY_TURNS: int = int(os.getenv("MAX_HISTORY_TURNS", "20"))
MAX_TOKENS: int = int(os.getenv("MAX_TOKENS", "2048"))


# ── Validation ────────────────────────────────────────────────────────────────
def validate() -> None:
    """Raise early if critical config is missing."""
    import urllib.request

    if not DB_PASSWORD:
        raise EnvironmentError("DB_PASSWORD is not set in .env")

    # Check Ollama is actually running
    try:
        with urllib.request.urlopen(f"{OLLAMA_BASE_URL}/api/tags", timeout=3) as r:
            r.read()
    except Exception:
        raise EnvironmentError(
            f"Cannot reach Ollama at {OLLAMA_BASE_URL}. "
            "Make sure Ollama is installed and running (`ollama serve`)."
        )