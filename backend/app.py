"""FastAPI application for the AI SQL Query Generator & Live Interactive Dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from backend.config import BASE_DIR, DEFAULT_MODELS, DatabaseConfig, LLMConfig
from backend.database import DatabaseManager
from backend.llm_engine import generate_sql_from_question, infer_chart_suggestion
from backend.storage import (
    add_history_entry,
    add_pinned_widget,
    clear_history,
    list_history,
    list_pinned_widgets,
    remove_pinned_widget,
)

FRONTEND_DIR = BASE_DIR / "frontend"

app = FastAPI(
    title="QueryPulse AI — Natural Language to SQL & Live Dashboard",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

db_manager = DatabaseManager()
base_llm_cfg = LLMConfig()


class ConnectRequest(BaseModel):
    db_type: str = Field(default="demo", pattern="^(demo|mysql)$")
    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "ecommerce_analytics"


class GenerateSQLRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    provider: str = "demo"
    model: str = ""
    api_key: str = ""
    ollama_base_url: str = ""
    auto_execute: bool = True


class ExecuteSQLRequest(BaseModel):
    sql: str = Field(..., min_length=1, max_length=10000)
    question: str = ""
    limit: int = Field(default=500, ge=1, le=2000)
    save_history: bool = False


class PinWidgetRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    question: str = ""
    sql: str = Field(..., min_length=1, max_length=10000)
    chart_type: str = "bar"
    x: str | None = None
    y: list[str] = Field(default_factory=list)


def _resolve_llm_config(req: GenerateSQLRequest) -> LLMConfig:
    provider = (req.provider or base_llm_cfg.provider or "demo").lower().strip()
    cfg = LLMConfig(
        provider=provider,
        model=req.model or base_llm_cfg.model or DEFAULT_MODELS.get(provider, ""),
        openai_api_key=base_llm_cfg.openai_api_key,
        google_api_key=base_llm_cfg.google_api_key,
        anthropic_api_key=base_llm_cfg.anthropic_api_key,
        ollama_base_url=req.ollama_base_url or base_llm_cfg.ollama_base_url,
    )
    if req.api_key:
        if provider == "openai":
            cfg.openai_api_key = req.api_key.strip()
        elif provider == "google":
            cfg.google_api_key = req.api_key.strip()
        elif provider == "anthropic":
            cfg.anthropic_api_key = req.api_key.strip()
    return cfg


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "connection": db_manager.connection_summary(),
        "default_provider": base_llm_cfg.provider,
    }


@app.get("/api/providers")
def get_providers() -> dict[str, Any]:
    return {
        "default_provider": base_llm_cfg.provider,
        "providers": [
            {
                "id": "demo",
                "name": "Demo Smart Engine (No API Key)",
                "default_model": DEFAULT_MODELS["demo"],
                "requires_key": False,
                "has_env_key": True,
            },
            {
                "id": "openai",
                "name": "OpenAI (LangChain)",
                "default_model": DEFAULT_MODELS["openai"],
                "requires_key": True,
                "has_env_key": bool(base_llm_cfg.openai_api_key),
            },
            {
                "id": "google",
                "name": "Google Gemini (LangChain)",
                "default_model": DEFAULT_MODELS["google"],
                "requires_key": True,
                "has_env_key": bool(base_llm_cfg.google_api_key),
            },
            {
                "id": "anthropic",
                "name": "Anthropic Claude (LangChain)",
                "default_model": DEFAULT_MODELS["anthropic"],
                "requires_key": True,
                "has_env_key": bool(base_llm_cfg.anthropic_api_key),
            },
            {
                "id": "ollama",
                "name": "Ollama Local LLM (LangChain)",
                "default_model": DEFAULT_MODELS["ollama"],
                "requires_key": False,
                "has_env_key": True,
                "base_url": base_llm_cfg.ollama_base_url,
            },
        ],
    }


@app.get("/api/schema")
def get_schema() -> dict[str, Any]:
    try:
        return db_manager.get_schema_overview()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.post("/api/connect")
def connect_database(req: ConnectRequest) -> dict[str, Any]:
    cfg = DatabaseConfig(
        db_type=req.db_type,
        mysql_host=req.mysql_host,
        mysql_port=req.mysql_port,
        mysql_user=req.mysql_user,
        mysql_password=req.mysql_password,
        mysql_database=req.mysql_database,
    )
    try:
        summary = db_manager.connect(cfg)
        schema = db_manager.get_schema_overview()
        return {"connection": summary, "schema": schema}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Database connection failed: {exc}") from exc


@app.post("/api/generate-sql")
def generate_sql(req: GenerateSQLRequest) -> dict[str, Any]:
    llm_cfg = _resolve_llm_config(req)
    try:
        generated = generate_sql_from_question(req.question, db_manager, llm_cfg)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"LLM generation failed: {exc}") from exc

    execution: dict[str, Any] | None = None
    execution_error: str | None = None

    if req.auto_execute and generated.get("sql"):
        try:
            execution = db_manager.execute_sql(generated["sql"])
            # Ensure chart columns actually exist in the returned result
            cols = set(execution["columns"])
            chart = generated.get("chart") or {}
            chart_x = chart.get("x")
            chart_y = [c for c in (chart.get("y") or []) if c in cols]
            if not chart_x or chart_x not in cols or not chart_y:
                generated["chart"] = infer_chart_suggestion(
                    execution["columns"], execution["rows"], chart.get("title") or req.question
                )
        except Exception as exc:
            execution_error = str(exc)

    add_history_entry(
        {
            "question": req.question,
            "sql": generated.get("sql", ""),
            "provider": generated.get("provider", llm_cfg.provider),
            "model": generated.get("model", ""),
            "row_count": execution["row_count"] if execution else None,
            "execution_ms": execution["execution_ms"] if execution else None,
            "chart": generated.get("chart"),
        }
    )

    return {
        "generated": generated,
        "execution": execution,
        "execution_error": execution_error,
    }


@app.post("/api/execute-sql")
def execute_sql_endpoint(req: ExecuteSQLRequest) -> dict[str, Any]:
    try:
        execution = db_manager.execute_sql(req.sql, limit=req.limit)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"SQL execution failed: {exc}") from exc

    chart = infer_chart_suggestion(
        execution["columns"],
        execution["rows"],
        req.question or "SQL Query Result",
    )

    if req.save_history:
        add_history_entry(
            {
                "question": req.question or "Manual SQL Query",
                "sql": execution["sql"],
                "provider": "manual",
                "model": db_manager.dialect,
                "row_count": execution["row_count"],
                "execution_ms": execution["execution_ms"],
                "chart": chart,
            }
        )

    return {
        "execution": execution,
        "chart": chart,
    }


@app.get("/api/dashboard/metrics")
def dashboard_metrics() -> dict[str, Any]:
    try:
        metrics = db_manager.get_dashboard_metrics()
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    pinned_results: list[dict[str, Any]] = []
    for widget in list_pinned_widgets():
        item = dict(widget)
        try:
            res = db_manager.execute_sql(widget["sql"], limit=100)
            item["data"] = res
            item["error"] = None
        except Exception as exc:
            item["data"] = None
            item["error"] = str(exc)
        pinned_results.append(item)

    metrics["pinned_widgets"] = pinned_results
    metrics["connection"] = db_manager.connection_summary()
    return metrics


@app.get("/api/history")
def get_history() -> dict[str, Any]:
    return {"items": list_history()}


@app.delete("/api/history")
def delete_history() -> dict[str, Any]:
    clear_history()
    return {"cleared": True}


@app.get("/api/pinned")
def get_pinned() -> dict[str, Any]:
    return {"widgets": list_pinned_widgets()}


@app.post("/api/pinned")
def create_pinned(req: PinWidgetRequest) -> dict[str, Any]:
    try:
        safe_sql = db_manager.validate_read_only_sql(req.sql)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    widget = add_pinned_widget(
        {
            "title": req.title,
            "question": req.question,
            "sql": safe_sql,
            "chart_type": req.chart_type,
            "x": req.x,
            "y": req.y,
        }
    )
    return {"widget": widget}


@app.delete("/api/pinned/{widget_id}")
def delete_pinned(widget_id: str) -> dict[str, Any]:
    removed = remove_pinned_widget(widget_id)
    if not removed:
        raise HTTPException(status_code=404, detail="Pinned widget not found.")
    return {"removed": True}


if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


@app.get("/")
def serve_index() -> FileResponse:
    index_path: Path = FRONTEND_DIR / "index.html"
    if not index_path.exists():
        raise HTTPException(status_code=404, detail="Frontend index.html not found.")
    return FileResponse(str(index_path))
