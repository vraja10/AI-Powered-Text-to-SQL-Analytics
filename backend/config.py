"""Application configuration and environment management."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

DEMO_DB_PATH = DATA_DIR / "demo_analytics.db"
HISTORY_FILE = DATA_DIR / "query_history.json"
PINNED_FILE = DATA_DIR / "pinned_widgets.json"


class DatabaseConfig(BaseModel):
    db_type: str = os.getenv("DB_TYPE", "demo")  # "demo" | "mysql"
    mysql_host: str = os.getenv("MYSQL_HOST", "localhost")
    mysql_port: int = int(os.getenv("MYSQL_PORT", "3306"))
    mysql_user: str = os.getenv("MYSQL_USER", "root")
    mysql_password: str = os.getenv("MYSQL_PASSWORD", "")
    mysql_database: str = os.getenv("MYSQL_DATABASE", "ecommerce_analytics")


class LLMConfig(BaseModel):
    provider: str = os.getenv("LLM_PROVIDER", "demo")  # demo | openai | google | anthropic | ollama
    model: str = os.getenv("LLM_MODEL", "")
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    google_api_key: str = os.getenv("GOOGLE_API_KEY", "")
    anthropic_api_key: str = os.getenv("ANTHROPIC_API_KEY", "")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")


DEFAULT_MODELS = {
    "demo": "smart-schema-mapper-v1",
    "openai": "gpt-4o-mini",
    "google": "gemini-2.5-flash",
    "anthropic": "claude-3-5-sonnet-latest",
    "ollama": "llama3.1",
}
