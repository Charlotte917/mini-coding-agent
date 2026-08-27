import os
from pathlib import Path

from dotenv import load_dotenv


ENV_FILE = Path(__file__).resolve().parent / ".env"
load_dotenv(ENV_FILE)


OPENAI_API_KEY = os.getenv("OPENAI_API_KEY") or os.getenv("API_KEY")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL") or os.getenv("BASE_URL")
OPENAI_MODEL = os.getenv("OPENAI_MODEL") or "qwen3-max"

MAX_TOTAL_TOKENS = None
MAX_COST_RMB = None

CONTEXT_MANAGEMENT_ENABLED = True
CONTEXT_MAX_MESSAGES = 30
CONTEXT_KEEP_RECENT_BLOCKS = 8
CONTEXT_MAX_TOOL_OUTPUT_CHARS = 4000
