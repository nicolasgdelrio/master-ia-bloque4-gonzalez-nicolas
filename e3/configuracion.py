"""Lee el entorno del bloque sin copiar credenciales."""
import os
from dotenv import load_dotenv

load_dotenv(os.getenv("E3_ENV_FILE") or None)
LOCAL = os.getenv("E3_OLLAMA_MODEL")
ANTHROPIC_URL = "http://127.0.0.1:11434" if LOCAL else "https://openrouter.ai/api"
OPENAI_URL = f"{ANTHROPIC_URL}/v1"
CLAUDE = LOCAL or os.getenv("ANTHROPIC_MODEL", "anthropic/claude-haiku-4.5")
CLASIFICADOR = LOCAL or os.getenv("OPENAI_MODEL", "openai/gpt-5.4-mini")
GEMINI = os.getenv("GEMINI_MODEL", "google/gemini-3.8-flash")
NANO = "openai/gpt-5.4-nano"

def clave():
    return "ollama" if LOCAL else os.environ["OPENROUTER_API_KEY"]
