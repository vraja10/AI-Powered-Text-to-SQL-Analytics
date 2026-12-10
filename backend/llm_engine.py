"""LangChain multi-provider Natural-Language-to-SQL engine with smart offline Demo fallback."""

from __future__ import annotations

import json
import re
from typing import Any

from backend.config import DEFAULT_MODELS, LLMConfig
from backend.database import DatabaseManager

SYSTEM_PROMPT = """You are an expert SQL data analyst and query generator.
Convert the user's English question into a single, accurate, read-only {dialect} SQL query using ONLY the tables and columns in the provided schema.

Database Dialect: {dialect}
Schema:
{schema}

Strict Rules:
1. Output ONLY valid JSON (no markdown outside the JSON object) with these exact keys:
   - "sql": string (a single read-only SELECT or WITH query valid for {dialect}; never use INSERT, UPDATE, DELETE, DROP, ALTER, or multiple statements)
   - "explanation": string (1-2 concise sentences explaining what the query calculates)
   - "chart": object with keys:
       - "type": one of "bar", "line", "area", "pie", "scatter", "table"
       - "x": column name for X-axis or category labels (or null if table)
       - "y": array of 1-3 numeric column names for Y-axis values
       - "title": short descriptive chart title
   - "follow_ups": array of 3 concise follow-up questions in plain English relevant to this schema
2. Use appropriate {dialect} date functions:
   - For MySQL: DATE_FORMAT(col, '%Y-%m'), YEAR(col), MONTH(col)
   - For SQLite: strftime('%Y-%m', col)
3. Prefer meaningful column aliases (e.g., total_revenue, order_count) and ORDER BY / LIMIT for rankings.
"""


def _extract_json_payload(raw_text: str) -> dict[str, Any]:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        text = match.group(0)
    data = json.loads(text)
    if not isinstance(data, dict) or "sql" not in data:
        raise ValueError("LLM response did not contain a valid 'sql' field.")
    return data


def infer_chart_suggestion(
    columns: list[str], rows: list[dict[str, Any]], title_hint: str = "Query Results"
) -> dict[str, Any]:
    """Infer an appropriate interactive JS chart configuration from tabular query output."""
    if not columns or not rows:
        return {"type": "table", "x": None, "y": [], "title": title_hint}

    numeric_cols: list[str] = []
    text_cols: list[str] = []
    for col in columns:
        sample_vals = [r.get(col) for r in rows[:20] if r.get(col) is not None]
        if sample_vals and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in sample_vals):
            if not col.lower().endswith("_id") and col.lower() != "id":
                numeric_cols.append(col)
            else:
                text_cols.append(col)
        else:
            text_cols.append(col)

    if not numeric_cols or not text_cols or len(rows) == 1:
        return {"type": "table", "x": None, "y": [], "title": title_hint}

    x_col = text_cols[0]
    y_cols = numeric_cols[:2]
    x_lower = x_col.lower()

    if any(k in x_lower for k in ("date", "month", "week", "year", "day", "time")):
        chart_type = "area" if len(y_cols) == 1 else "line"
    elif len(rows) <= 6 and len(y_cols) == 1 and any(
        k in x_lower for k in ("status", "channel", "segment", "category", "method", "priority")
    ):
        chart_type = "pie"
    else:
        chart_type = "bar"

    return {
        "type": chart_type,
        "x": x_col,
        "y": y_cols,
        "title": title_hint,
    }


def _build_langchain_llm(cfg: LLMConfig):
    provider = cfg.provider.lower().strip()
    model_name = (cfg.model or "").strip() or DEFAULT_MODELS.get(provider, "")

    if provider == "openai":
        if not cfg.openai_api_key:
            raise ValueError("OpenAI API key is required for the OpenAI provider.")
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=model_name,
            api_key=cfg.openai_api_key,
            temperature=0,
        )

    if provider == "google":
        if not cfg.google_api_key:
            raise ValueError("Google API key is required for the Google Gemini provider.")
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=cfg.google_api_key,
            temperature=0,
        )

    if provider == "anthropic":
        if not cfg.anthropic_api_key:
            raise ValueError("Anthropic API key is required for the Anthropic provider.")
        from langchain_anthropic import ChatAnthropic

        return ChatAnthropic(
            model=model_name,
            api_key=cfg.anthropic_api_key,
            temperature=0,
        )

    if provider == "ollama":
        from langchain_ollama import ChatOllama

        return ChatOllama(
            model=model_name,
            base_url=cfg.ollama_base_url or "http://localhost:11434",
            temperature=0,
        )

    raise ValueError(f"Unsupported live LLM provider: {provider}")


def _generate_with_langchain(
    question: str,
    db_manager: DatabaseManager,
    llm_cfg: LLMConfig,
) -> dict[str, Any]:
    from langchain_community.utilities import SQLDatabase
    from langchain_core.output_parsers import StrOutputParser
    from langchain_core.prompts import ChatPromptTemplate

    assert db_manager.engine is not None
    # Use LangChain SQLDatabase for live schema/table awareness
    lc_db = SQLDatabase(db_manager.engine, sample_rows_in_table_info=2)
    schema_info = lc_db.get_table_info()
    dialect = "MySQL" if db_manager.dialect == "mysql" else "SQLite"

    llm = _build_langchain_llm(llm_cfg)
    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", SYSTEM_PROMPT),
            ("human", "Question: {question}"),
        ]
    )
    chain = prompt | llm | StrOutputParser()
    raw_output = chain.invoke(
        {
            "dialect": dialect,
            "schema": schema_info,
            "question": question,
        }
    )

    payload = _extract_json_payload(raw_output)
    return {
        "sql": str(payload.get("sql", "")).strip(),
        "explanation": str(payload.get("explanation", "Generated via LangChain.")).strip(),
        "chart": payload.get("chart") or {"type": "bar", "x": None, "y": [], "title": question},
        "follow_ups": payload.get("follow_ups") or [],
        "provider": llm_cfg.provider,
        "model": llm_cfg.model or DEFAULT_MODELS.get(llm_cfg.provider, ""),
        "mode": "langchain_llm",
    }


def _generate_demo_sql(
    question: str,
    db_manager: DatabaseManager,
) -> dict[str, Any]:
    """Schema-aware offline demo translator (zero API key required)."""
    q = question.lower().strip()
    is_mysql = db_manager.dialect == "mysql"
    month_expr = "DATE_FORMAT(o.order_date, '%Y-%m')" if is_mysql else "strftime('%Y-%m', o.order_date)"
    overview = db_manager.get_schema_overview()
    table_names = {t["name"] for t in overview["tables"]}

    # Support custom user MySQL schemas gracefully in demo mode too
    core_tables = {"customers", "products", "orders", "order_items"}
    if not core_tables.issubset(table_names):
        matched = next((t for t in overview["tables"] if t["name"].lower() in q), None)
        target = matched or (overview["tables"][0] if overview["tables"] else None)
        if not target:
            raise ValueError("No tables found in the connected database.")
        tname = target["name"]
        cols = [c["name"] for c in target["columns"][:6]]
        return {
            "sql": f"SELECT {', '.join(cols)} FROM {tname} LIMIT 50",
            "explanation": f"Demo mode inspected table '{tname}' from your connected schema. Connect an LLM provider for full natural-language queries on custom schemas.",
            "chart": {"type": "table", "x": None, "y": [], "title": f"Preview of {tname}"},
            "follow_ups": [f"Show all rows from {tname}", f"Count total rows in {tname}"],
            "provider": "demo",
            "model": DEFAULT_MODELS["demo"],
            "mode": "demo_rule_engine",
        }

    # 1. Monthly / trend revenue & orders
    if any(k in q for k in ("month", "monthly", "trend", "over time", "timeline", "growth")):
        return {
            "sql": (
                f"SELECT {month_expr} AS month,\n"
                "       COUNT(*) AS total_orders,\n"
                "       ROUND(SUM(o.total_amount), 2) AS total_revenue,\n"
                "       ROUND(AVG(o.total_amount), 2) AS avg_order_value\n"
                "FROM orders o\n"
                "WHERE o.status NOT IN ('Cancelled', 'Refunded')\n"
                f"GROUP BY {month_expr}\n"
                "ORDER BY month ASC"
            ),
            "explanation": "Aggregates completed order count, total revenue, and average order value grouped chronologically by month.",
            "chart": {
                "type": "area",
                "x": "month",
                "y": ["total_revenue"],
                "title": "Monthly Revenue Trend",
            },
            "follow_ups": [
                "Which product categories generated the most revenue?",
                "Show revenue breakdown by country",
                "Compare sales channels by revenue and orders",
            ],
        }

    # 2. Campaign ROI / ROAS / marketing
    if any(k in q for k in ("campaign", "marketing", "roas", "roi", "ad", "conversion")):
        return {
            "sql": (
                "SELECT campaign_name,\n"
                "       channel,\n"
                "       spend,\n"
                "       attributed_revenue,\n"
                "       conversions,\n"
                "       ROUND(attributed_revenue / NULLIF(spend, 0), 2) AS roas\n"
                "FROM marketing_campaigns\n"
                "ORDER BY roas DESC"
            ),
            "explanation": "Ranks marketing campaigns by Return on Ad Spend (ROAS), comparing spend against attributed revenue and conversions.",
            "chart": {
                "type": "bar",
                "x": "campaign_name",
                "y": ["attributed_revenue", "spend"],
                "title": "Marketing Campaign Spend vs Attributed Revenue",
            },
            "follow_ups": [
                "Which sales channel brings the highest revenue?",
                "Show monthly revenue trend in 2026",
                "Who are the top 10 customers by lifetime value?",
            ],
        }

    # 3. Support tickets / SLA / priority
    if any(k in q for k in ("ticket", "support", "sla", "resolution", "satisfaction", "issue")):
        return {
            "sql": (
                "SELECT category,\n"
                "       priority,\n"
                "       COUNT(*) AS ticket_count,\n"
                "       ROUND(AVG(resolution_hours), 1) AS avg_resolution_hours,\n"
                "       ROUND(AVG(satisfaction_score), 2) AS avg_csat\n"
                "FROM support_tickets\n"
                "GROUP BY category, priority\n"
                "ORDER BY ticket_count DESC"
            ),
            "explanation": "Summarizes support ticket volume, average resolution time in hours, and CSAT score grouped by category and priority.",
            "chart": {
                "type": "bar",
                "x": "category",
                "y": ["ticket_count"],
                "title": "Support Tickets by Category",
            },
            "follow_ups": [
                "Show all open or in-progress support tickets",
                "Which customers filed the most support tickets?",
                "Show order status distribution",
            ],
        }

    # 4. Top products / profit margin / best selling
    if any(k in q for k in ("product", "sku", "margin", "profit", "best selling", "top selling", "stock", "inventory")):
        return {
            "sql": (
                "SELECT p.product_name,\n"
                "       p.category,\n"
                "       SUM(oi.quantity) AS units_sold,\n"
                "       ROUND(SUM(oi.line_total), 2) AS revenue,\n"
                "       ROUND(SUM(oi.line_total - (p.cost_price * oi.quantity)), 2) AS gross_profit\n"
                "FROM order_items oi\n"
                "JOIN products p ON oi.product_id = p.product_id\n"
                "JOIN orders o ON oi.order_id = o.order_id\n"
                "WHERE o.status NOT IN ('Cancelled', 'Refunded')\n"
                "GROUP BY p.product_id, p.product_name, p.category\n"
                "ORDER BY revenue DESC\n"
                "LIMIT 10"
            ),
            "explanation": "Joins order items with products and completed orders to calculate units sold, total revenue, and gross profit for the top 10 products.",
            "chart": {
                "type": "bar",
                "x": "product_name",
                "y": ["revenue", "gross_profit"],
                "title": "Top Products: Revenue vs Gross Profit",
            },
            "follow_ups": [
                "Show revenue breakdown by product category",
                "Which products have low stock under 50 units?",
                "Show monthly revenue trend",
            ],
        }

    # 5. Category breakdown
    if any(k in q for k in ("category", "categories")):
        return {
            "sql": (
                "SELECT p.category,\n"
                "       COUNT(DISTINCT o.order_id) AS orders,\n"
                "       SUM(oi.quantity) AS units_sold,\n"
                "       ROUND(SUM(oi.line_total), 2) AS revenue\n"
                "FROM order_items oi\n"
                "JOIN products p ON oi.product_id = p.product_id\n"
                "JOIN orders o ON oi.order_id = o.order_id\n"
                "WHERE o.status NOT IN ('Cancelled', 'Refunded')\n"
                "GROUP BY p.category\n"
                "ORDER BY revenue DESC"
            ),
            "explanation": "Breaks down total revenue, order count, and units sold across each product category.",
            "chart": {
                "type": "pie",
                "x": "category",
                "y": ["revenue"],
                "title": "Revenue Share by Product Category",
            },
            "follow_ups": [
                "What are the top 10 products by profit?",
                "Compare revenue across customer segments",
                "Show monthly revenue growth",
            ],
        }

    # 6. Country / region / geography
    if any(k in q for k in ("country", "countries", "region", "city", "cities", "geography", "location")):
        return {
            "sql": (
                "SELECT c.country,\n"
                "       COUNT(DISTINCT c.customer_id) AS customers,\n"
                "       COUNT(o.order_id) AS total_orders,\n"
                "       ROUND(SUM(o.total_amount), 2) AS total_revenue\n"
                "FROM customers c\n"
                "JOIN orders o ON c.customer_id = o.customer_id\n"
                "WHERE o.status NOT IN ('Cancelled', 'Refunded')\n"
                "GROUP BY c.country\n"
                "ORDER BY total_revenue DESC"
            ),
            "explanation": "Calculates unique customers, order volume, and net revenue grouped by customer country.",
            "chart": {
                "type": "bar",
                "x": "country",
                "y": ["total_revenue"],
                "title": "Revenue by Country",
            },
            "follow_ups": [
                "Who are the top customers in India or United States?",
                "Show revenue by customer segment",
                "Show sales channel performance",
            ],
        }

    # 7. Customer segment / VIP / Enterprise / top customers
    if any(k in q for k in ("segment", "vip", "enterprise", "smb", "consumer")):
        return {
            "sql": (
                "SELECT c.segment,\n"
                "       COUNT(DISTINCT c.customer_id) AS customers,\n"
                "       COUNT(o.order_id) AS orders,\n"
                "       ROUND(SUM(o.total_amount), 2) AS total_revenue,\n"
                "       ROUND(AVG(o.total_amount), 2) AS avg_order_value\n"
                "FROM customers c\n"
                "JOIN orders o ON c.customer_id = o.customer_id\n"
                "WHERE o.status NOT IN ('Cancelled', 'Refunded')\n"
                "GROUP BY c.segment\n"
                "ORDER BY total_revenue DESC"
            ),
            "explanation": "Compares customer segments (Enterprise, VIP, SMB, Consumer) by total spend, order count, and average order value.",
            "chart": {
                "type": "pie",
                "x": "segment",
                "y": ["total_revenue"],
                "title": "Revenue by Customer Segment",
            },
            "follow_ups": [
                "List the top 10 highest spending customers",
                "Show revenue by country",
                "Show marketing campaign ROAS",
            ],
        }

    if any(k in q for k in ("customer", "customers", "buyer", "client", "lifetime", "ltv", "top spender")):
        return {
            "sql": (
                "SELECT c.full_name,\n"
                "       c.segment,\n"
                "       c.country,\n"
                "       COUNT(o.order_id) AS order_count,\n"
                "       ROUND(SUM(o.total_amount), 2) AS total_spent\n"
                "FROM customers c\n"
                "JOIN orders o ON c.customer_id = o.customer_id\n"
                "WHERE o.status NOT IN ('Cancelled', 'Refunded')\n"
                "GROUP BY c.customer_id, c.full_name, c.segment, c.country\n"
                "ORDER BY total_spent DESC\n"
                "LIMIT 10"
            ),
            "explanation": "Finds the top 10 customers ranked by total completed order revenue along with their segment and country.",
            "chart": {
                "type": "bar",
                "x": "full_name",
                "y": ["total_spent"],
                "title": "Top 10 Customers by Total Spend",
            },
            "follow_ups": [
                "Break down revenue by customer segment",
                "Show revenue by country",
                "Which customers have open support tickets?",
            ],
        }

    # 8. Channel / payment method
    if any(k in q for k in ("channel", "web", "mobile", "partner", "direct", "payment", "upi", "paypal", "card")):
        col = "payment_method" if any(k in q for k in ("payment", "upi", "paypal", "card", "wire")) else "sales_channel"
        label = "Payment Method" if col == "payment_method" else "Sales Channel"
        return {
            "sql": (
                f"SELECT {col},\n"
                "       COUNT(*) AS order_count,\n"
                "       ROUND(SUM(total_amount), 2) AS total_revenue,\n"
                "       ROUND(AVG(total_amount), 2) AS avg_order_value\n"
                "FROM orders\n"
                "WHERE status NOT IN ('Cancelled', 'Refunded')\n"
                f"GROUP BY {col}\n"
                "ORDER BY total_revenue DESC"
            ),
            "explanation": f"Groups completed orders by {label.lower()} to compare order volume, total revenue, and average order value.",
            "chart": {
                "type": "bar",
                "x": col,
                "y": ["total_revenue"],
                "title": f"Revenue by {label}",
            },
            "follow_ups": [
                "Show order counts by fulfillment status",
                "Show monthly revenue trend",
                "Which marketing campaigns had the best ROI?",
            ],
        }

    # 9. Order status / cancelled / refunded
    if any(k in q for k in ("status", "cancel", "refund", "delivered", "shipped", "processing", "fulfill")):
        return {
            "sql": (
                "SELECT status,\n"
                "       COUNT(*) AS order_count,\n"
                "       ROUND(SUM(total_amount), 2) AS total_amount,\n"
                "       ROUND(AVG(total_amount), 2) AS avg_amount\n"
                "FROM orders\n"
                "GROUP BY status\n"
                "ORDER BY order_count DESC"
            ),
            "explanation": "Summarizes all orders across fulfillment statuses (Delivered, Shipped, Processing, Cancelled, Refunded).",
            "chart": {
                "type": "pie",
                "x": "status",
                "y": ["order_count"],
                "title": "Orders by Status",
            },
            "follow_ups": [
                "Show the 15 most recent orders",
                "Show monthly revenue trend",
                "Show support tickets by priority",
            ],
        }

    # 10. Default / recent high-value orders
    return {
        "sql": (
            "SELECT o.order_id,\n"
            "       c.full_name AS customer_name,\n"
            "       c.segment,\n"
            "       c.country,\n"
            "       o.order_date,\n"
            "       o.status,\n"
            "       o.sales_channel,\n"
            "       o.total_amount\n"
            "FROM orders o\n"
            "JOIN customers c ON o.customer_id = c.customer_id\n"
            "ORDER BY o.order_date DESC\n"
            "LIMIT 20"
        ),
        "explanation": (
            "Displays the 20 most recent orders joined with customer details. "
            "(Demo mode matched a general order overview; select OpenAI, Gemini, Anthropic, or Ollama for arbitrary free-form LLM generation.)"
        ),
        "chart": {
            "type": "bar",
            "x": "customer_name",
            "y": ["total_amount"],
            "title": "Recent Order Amounts",
        },
        "follow_ups": [
            "Show monthly revenue trend",
            "What are the top 10 products by revenue and profit?",
            "Compare marketing campaign ROAS",
        ],
    }


def generate_sql_from_question(
    question: str,
    db_manager: DatabaseManager,
    llm_cfg: LLMConfig,
) -> dict[str, Any]:
    """Generate SQL, explanation, and chart recommendation from an English question."""
    provider = (llm_cfg.provider or "demo").lower().strip()
    if provider == "demo":
        res = _generate_demo_sql(question, db_manager)
        res["provider"] = "demo"
        res["model"] = DEFAULT_MODELS["demo"]
        res["mode"] = "demo_rule_engine"
        return res

    return _generate_with_langchain(question, db_manager, llm_cfg)
