"""Local JSON persistence for query history and pinned live dashboard widgets."""

from __future__ import annotations

import datetime
import json
import uuid
from pathlib import Path
from typing import Any

from backend.config import HISTORY_FILE, PINNED_FILE


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def list_history(limit: int = 30) -> list[dict[str, Any]]:
    items = _read_json(HISTORY_FILE, [])
    return items[:limit]


def add_history_entry(entry: dict[str, Any]) -> dict[str, Any]:
    items = _read_json(HISTORY_FILE, [])
    record = {
        "id": uuid.uuid4().hex[:10],
        "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        **entry,
    }
    items.insert(0, record)
    _write_json(HISTORY_FILE, items[:50])
    return record


def clear_history() -> None:
    _write_json(HISTORY_FILE, [])


def list_pinned_widgets() -> list[dict[str, Any]]:
    widgets = _read_json(PINNED_FILE, [])
    if not widgets:
        # Provide 2 starter pinned widgets so the Live Dashboard's Pinned section is immediately useful
        widgets = [
            {
                "id": "starter-country-rev",
                "title": "Revenue by Country",
                "question": "Show total revenue and order count by customer country",
                "sql": (
                    "SELECT c.country, COUNT(o.order_id) AS orders, "
                    "ROUND(SUM(o.total_amount), 2) AS revenue "
                    "FROM customers c JOIN orders o ON c.customer_id = o.customer_id "
                    "WHERE o.status NOT IN ('Cancelled', 'Refunded') "
                    "GROUP BY c.country ORDER BY revenue DESC"
                ),
                "chart_type": "bar",
                "x": "country",
                "y": ["revenue"],
                "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            },
            {
                "id": "starter-top-products",
                "title": "Top 6 Products by Revenue",
                "question": "Top 6 products by total revenue and units sold",
                "sql": (
                    "SELECT p.product_name, p.category, SUM(oi.quantity) AS units_sold, "
                    "ROUND(SUM(oi.line_total), 2) AS revenue "
                    "FROM order_items oi JOIN products p ON oi.product_id = p.product_id "
                    "JOIN orders o ON oi.order_id = o.order_id "
                    "WHERE o.status NOT IN ('Cancelled', 'Refunded') "
                    "GROUP BY p.product_id, p.product_name, p.category "
                    "ORDER BY revenue DESC LIMIT 6"
                ),
                "chart_type": "bar",
                "x": "product_name",
                "y": ["revenue"],
                "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
            },
        ]
        _write_json(PINNED_FILE, widgets)
    return widgets


def add_pinned_widget(widget: dict[str, Any]) -> dict[str, Any]:
    widgets = list_pinned_widgets()
    record = {
        "id": uuid.uuid4().hex[:10],
        "created_at": datetime.datetime.now().isoformat(timespec="seconds"),
        **widget,
    }
    widgets.insert(0, record)
    _write_json(PINNED_FILE, widgets[:12])
    return record


def remove_pinned_widget(widget_id: str) -> bool:
    widgets = list_pinned_widgets()
    filtered = [w for w in widgets if w.get("id") != widget_id]
    if len(filtered) == len(widgets):
        return False
    _write_json(PINNED_FILE, filtered)
    return True
