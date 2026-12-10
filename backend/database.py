"""Database connection, MySQL/SQLite management, schema introspection, and safe SQL execution."""

from __future__ import annotations

import datetime
import decimal
import random
import re
import sqlite3
import time
from typing import Any
from urllib.parse import quote_plus

import sqlparse
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine

from backend.config import DEMO_DB_PATH, DatabaseConfig

FORBIDDEN_SQL_KEYWORDS = {
    "INSERT",
    "UPDATE",
    "DELETE",
    "DROP",
    "ALTER",
    "TRUNCATE",
    "CREATE",
    "REPLACE",
    "GRANT",
    "REVOKE",
    "MERGE",
    "CALL",
    "EXEC",
    "EXECUTE",
    "ATTACH",
    "DETACH",
    "PRAGMA",
    "VACUUM",
    "INTO OUTFILE",
    "INTO DUMPFILE",
}

ALLOWED_LEADING_KEYWORDS = {"SELECT", "WITH", "SHOW", "DESCRIBE", "DESC", "EXPLAIN"}


def _serialize_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, decimal.Decimal):
        return float(val)
    if isinstance(val, (datetime.datetime, datetime.date)):
        return val.isoformat()
    if isinstance(val, bytes):
        try:
            return val.decode("utf-8")
        except UnicodeDecodeError:
            return val.hex()
    return val


def ensure_demo_database() -> None:
    """Create and seed the built-in SQLite demo analytics database if missing or empty."""
    if DEMO_DB_PATH.exists() and DEMO_DB_PATH.stat().st_size > 0:
        conn = sqlite3.connect(DEMO_DB_PATH)
        try:
            cur = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='orders'"
            )
            if cur.fetchone():
                return
        finally:
            conn.close()

    conn = sqlite3.connect(DEMO_DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON;")
    cur = conn.cursor()

    cur.executescript(
        """
        DROP TABLE IF EXISTS support_tickets;
        DROP TABLE IF EXISTS order_items;
        DROP TABLE IF EXISTS orders;
        DROP TABLE IF EXISTS products;
        DROP TABLE IF EXISTS customers;
        DROP TABLE IF EXISTS marketing_campaigns;

        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            segment TEXT NOT NULL,
            country TEXT NOT NULL,
            city TEXT NOT NULL,
            signup_date DATE NOT NULL,
            lifetime_value REAL NOT NULL DEFAULT 0.0
        );

        CREATE TABLE products (
            product_id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT NOT NULL UNIQUE,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            unit_price REAL NOT NULL,
            cost_price REAL NOT NULL,
            stock_quantity INTEGER NOT NULL DEFAULT 0,
            rating REAL NOT NULL DEFAULT 4.5
        );

        CREATE TABLE orders (
            order_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            order_date DATETIME NOT NULL,
            status TEXT NOT NULL,
            payment_method TEXT NOT NULL,
            sales_channel TEXT NOT NULL,
            shipping_cost REAL NOT NULL DEFAULT 0.0,
            total_amount REAL NOT NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
        );

        CREATE TABLE order_items (
            order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            product_id INTEGER NOT NULL,
            quantity INTEGER NOT NULL,
            unit_price REAL NOT NULL,
            discount_pct REAL NOT NULL DEFAULT 0.0,
            line_total REAL NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders(order_id),
            FOREIGN KEY (product_id) REFERENCES products(product_id)
        );

        CREATE TABLE support_tickets (
            ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_id INTEGER NOT NULL,
            order_id INTEGER NULL,
            category TEXT NOT NULL,
            priority TEXT NOT NULL,
            status TEXT NOT NULL,
            created_at DATETIME NOT NULL,
            resolution_hours REAL NULL,
            satisfaction_score REAL NULL,
            FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
            FOREIGN KEY (order_id) REFERENCES orders(order_id)
        );

        CREATE TABLE marketing_campaigns (
            campaign_id INTEGER PRIMARY KEY AUTOINCREMENT,
            campaign_name TEXT NOT NULL,
            channel TEXT NOT NULL,
            start_date DATE NOT NULL,
            end_date DATE NOT NULL,
            budget REAL NOT NULL,
            spend REAL NOT NULL,
            conversions INTEGER NOT NULL,
            attributed_revenue REAL NOT NULL
        );
        """
    )

    rng = random.Random(42)

    customer_seed = [
        ("Aarav Sharma", "Enterprise", "India", "Bengaluru"),
        ("Maya Lin", "VIP", "United States", "San Francisco"),
        ("Liam O'Connor", "SMB", "United Kingdom", "London"),
        ("Sofia Rossi", "Consumer", "Germany", "Berlin"),
        ("Noah Takahashi", "Enterprise", "Japan", "Tokyo"),
        ("Priya Nair", "VIP", "India", "Mumbai"),
        ("Elena Vance", "SMB", "United States", "Austin"),
        ("Lucas Meyer", "Consumer", "Canada", "Toronto"),
        ("Zara Al-Mansoor", "Enterprise", "UAE", "Dubai"),
        ("Ethan Brooks", "SMB", "United States", "New York"),
        ("Chloe Dubois", "VIP", "France", "Paris"),
        ("Mateo Silva", "Consumer", "Brazil", "Sao Paulo"),
        ("Hana Kim", "Enterprise", "South Korea", "Seoul"),
        ("Oliver Wright", "SMB", "United Kingdom", "Manchester"),
        ("Ananya Iyer", "VIP", "India", "Hyderabad"),
        ("Daniel Weber", "Consumer", "Germany", "Munich"),
        ("Isabella Garcia", "SMB", "Spain", "Madrid"),
        ("Ryan Patel", "Enterprise", "United States", "Seattle"),
        ("Mia Chen", "VIP", "Singapore", "Singapore"),
        ("Karan Verma", "SMB", "India", "Pune"),
        ("Emma Johansson", "Consumer", "Sweden", "Stockholm"),
        ("David Kim", "Enterprise", "United States", "Chicago"),
        ("Nadia Petrov", "SMB", "Canada", "Vancouver"),
        ("Sora Watanabe", "VIP", "Japan", "Osaka"),
    ]

    for idx, (name, segment, country, city) in enumerate(customer_seed, start=1):
        email = name.lower().replace(" ", ".").replace("'", "") + f"{idx}@example.com"
        signup = datetime.date(2025, 1, 1) + datetime.timedelta(days=rng.randint(10, 340))
        cur.execute(
            """
            INSERT INTO customers (full_name, email, segment, country, city, signup_date, lifetime_value)
            VALUES (?, ?, ?, ?, ?, ?, 0.0)
            """,
            (name, email, segment, country, city, signup.isoformat()),
        )

    products_seed = [
        ("SKU-CLD-01", "CloudSync Pro License", "SaaS & Licenses", 499.0, 85.0, 999, 4.86),
        ("SKU-AI-02", "DataPulse AI Analytics", "SaaS & Licenses", 299.0, 45.0, 999, 4.91),
        ("SKU-SEC-03", "ZeroTrust SSO Suite", "SaaS & Licenses", 399.0, 62.0, 999, 4.78),
        ("SKU-MON-04", "UltraView 34 Curved Monitor", "Electronics", 799.0, 470.0, 34, 4.82),
        ("SKU-AUD-05", "StudioANC Pro Headphones", "Electronics", 299.0, 138.0, 82, 4.75),
        ("SKU-CAM-06", "StreamCast 4K Webcam", "Electronics", 189.0, 82.0, 115, 4.61),
        ("SKU-DSK-07", "ErgoFlow Standing Desk", "Office Hardware", 649.0, 375.0, 40, 4.73),
        ("SKU-CHR-08", "AeroMesh Ergonomic Chair", "Office Hardware", 549.0, 290.0, 29, 4.69),
        ("SKU-KEY-09", "MechType Wireless Keyboard", "Accessories", 159.0, 64.0, 160, 4.66),
        ("SKU-DOC-10", "ThunderDock Pro Hub", "Accessories", 219.0, 96.0, 74, 4.58),
        ("SKU-MSE-11", "PrecisionTrack Vertical Mouse", "Accessories", 99.0, 36.0, 210, 4.52),
        ("SKU-KEY-12", "VaultGuard Hardware Key", "Security", 89.0, 28.0, 340, 4.92),
    ]
    cur.executemany(
        """
        INSERT INTO products (sku, product_name, category, unit_price, cost_price, stock_quantity, rating)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        products_seed,
    )

    campaigns_seed = [
        ("Q1 Cloud Modernization", "Search Ads", "2026-01-05", "2026-03-31", 25000.0, 23400.0, 312, 98400.0),
        ("Spring Hardware Refresh", "Social Media", "2026-03-01", "2026-05-15", 18000.0, 17250.0, 198, 61200.0),
        ("Enterprise Security Summit", "Webinar", "2026-04-10", "2026-06-20", 12000.0, 11400.0, 145, 74500.0),
        ("VIP Loyalty Retention", "Email", "2026-06-01", "2026-08-31", 6500.0, 5980.0, 264, 83900.0),
        ("Partner Accelerator Q3", "Affiliate", "2026-07-15", "2026-10-15", 15000.0, 13800.0, 176, 54300.0),
        ("Year-End AI Suite Push", "Search Ads", "2026-10-01", "2026-12-10", 30000.0, 27100.0, 389, 132600.0),
    ]
    cur.executemany(
        """
        INSERT INTO marketing_campaigns (campaign_name, channel, start_date, end_date, budget, spend, conversions, attributed_revenue)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        campaigns_seed,
    )

    statuses = ["Delivered", "Delivered", "Delivered", "Delivered", "Shipped", "Processing", "Cancelled", "Refunded"]
    payments = ["Credit Card", "UPI", "PayPal", "Wire Transfer"]
    channels = ["Web", "Mobile App", "Partner", "Direct Sales"]

    customer_ltv: dict[int, float] = {i: 0.0 for i in range(1, len(customer_seed) + 1)}

    order_id = 1
    for month in range(1, 13):
        max_day = 10 if month == 12 else 28
        orders_this_month = rng.randint(10, 16) + (month // 2)
        for _ in range(orders_this_month):
            cust_id = rng.randint(1, len(customer_seed))
            day = rng.randint(1, max_day)
            hour = rng.randint(8, 21)
            minute = rng.randint(0, 59)
            order_dt = datetime.datetime(2026, month, day, hour, minute, 0)
            if month == 12 and day >= 7:
                status = rng.choice(["Processing", "Shipped", "Delivered"])
            else:
                status = rng.choice(statuses)
            payment = rng.choice(payments)
            channel = rng.choice(channels)
            shipping = 0.0 if channel == "Direct Sales" else rng.choice([0.0, 12.0, 15.0, 25.0])

            num_items = rng.randint(1, 3)
            chosen_products = rng.sample(range(1, len(products_seed) + 1), num_items)
            order_subtotal = 0.0
            items_to_insert = []
            for pid in chosen_products:
                unit_price = products_seed[pid - 1][3]
                qty = rng.randint(1, 5) if products_seed[pid - 1][2] == "SaaS & Licenses" else rng.randint(1, 2)
                discount = rng.choice([0.0, 0.0, 0.0, 5.0, 10.0])
                line_total = round(qty * unit_price * (1.0 - discount / 100.0), 2)
                order_subtotal += line_total
                items_to_insert.append((order_id, pid, qty, unit_price, discount, line_total))

            total_amount = round(order_subtotal + shipping, 2)
            cur.execute(
                """
                INSERT INTO orders (order_id, customer_id, order_date, status, payment_method, sales_channel, shipping_cost, total_amount)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (order_id, cust_id, order_dt.strftime("%Y-%m-%d %H:%M:%S"), status, payment, channel, shipping, total_amount),
            )
            cur.executemany(
                """
                INSERT INTO order_items (order_id, product_id, quantity, unit_price, discount_pct, line_total)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                items_to_insert,
            )
            if status not in ("Cancelled", "Refunded"):
                customer_ltv[cust_id] += total_amount
            order_id += 1

    for cid, ltv in customer_ltv.items():
        cur.execute(
            "UPDATE customers SET lifetime_value = ? WHERE customer_id = ?",
            (round(ltv, 2), cid),
        )

    ticket_categories = ["Shipping", "Billing", "Product Defect", "Account", "Feature Request"]
    ticket_priorities = ["Low", "Medium", "High", "Critical"]
    ticket_statuses = ["Resolved", "Closed", "Resolved", "In Progress", "Open"]
    for _ in range(28):
        cid = rng.randint(1, len(customer_seed))
        oid = rng.randint(1, order_id - 1)
        cat = rng.choice(ticket_categories)
        prio = rng.choice(ticket_priorities)
        t_status = rng.choice(ticket_statuses)
        t_dt = datetime.datetime(2026, rng.randint(2, 12), rng.randint(1, 10), rng.randint(9, 18), 0, 0)
        res_hours = round(rng.uniform(2.5, 48.0), 1) if t_status in ("Resolved", "Closed") else None
        sat_score = round(rng.uniform(3.6, 5.0), 2) if t_status in ("Resolved", "Closed") else None
        cur.execute(
            """
            INSERT INTO support_tickets (customer_id, order_id, category, priority, status, created_at, resolution_hours, satisfaction_score)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cid, oid, cat, prio, t_status, t_dt.strftime("%Y-%m-%d %H:%M:%S"), res_hours, sat_score),
        )

    conn.commit()
    conn.close()


class DatabaseManager:
    """Manages active SQLAlchemy engine (Demo SQLite or live MySQL), schema inspection, and safe queries."""

    def __init__(self, initial_config: DatabaseConfig | None = None) -> None:
        self.config = initial_config or DatabaseConfig()
        self.engine: Engine | None = None
        self.dialect: str = "sqlite"
        self.connect(self.config)

    def _build_engine(self, cfg: DatabaseConfig) -> tuple[Engine, str]:
        if cfg.db_type == "mysql":
            user = quote_plus(cfg.mysql_user)
            password = quote_plus(cfg.mysql_password)
            db_name = quote_plus(cfg.mysql_database)
            uri = (
                f"mysql+pymysql://{user}:{password}@{cfg.mysql_host}:{cfg.mysql_port}/{db_name}"
                "?charset=utf8mb4"
            )
            engine = create_engine(uri, pool_pre_ping=True, pool_recycle=1800)
            return engine, "mysql"

        ensure_demo_database()
        uri = f"sqlite:///{DEMO_DB_PATH.as_posix()}"
        engine = create_engine(uri, connect_args={"check_same_thread": False})
        return engine, "sqlite"

    def connect(self, cfg: DatabaseConfig) -> dict[str, Any]:
        engine, dialect = self._build_engine(cfg)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        if self.engine is not None:
            self.engine.dispose()
        self.engine = engine
        self.dialect = dialect
        self.config = cfg
        return self.connection_summary()

    def connection_summary(self) -> dict[str, Any]:
        if self.config.db_type == "mysql":
            return {
                "db_type": "mysql",
                "dialect": "MySQL",
                "host": self.config.mysql_host,
                "port": self.config.mysql_port,
                "database": self.config.mysql_database,
                "user": self.config.mysql_user,
                "label": f"MySQL • {self.config.mysql_host}:{self.config.mysql_port}/{self.config.mysql_database}",
            }
        return {
            "db_type": "demo",
            "dialect": "SQLite (Demo)",
            "host": "local",
            "port": None,
            "database": "demo_analytics.db",
            "user": "demo",
            "label": "Demo Analytics DB (MySQL-compatible schema)",
        }

    def get_schema_overview(self) -> dict[str, Any]:
        assert self.engine is not None
        insp = inspect(self.engine)
        table_names = insp.get_table_names()
        tables: list[dict[str, Any]] = []

        with self.engine.connect() as conn:
            for tname in table_names:
                pk_cols = set(insp.get_pk_constraint(tname).get("constrained_columns") or [])
                fk_map: dict[str, str] = {}
                for fk in insp.get_foreign_keys(tname):
                    ref_table = fk.get("referred_table")
                    ref_cols = fk.get("referred_columns") or []
                    for i, c in enumerate(fk.get("constrained_columns") or []):
                        ref_col = ref_cols[i] if i < len(ref_cols) else ""
                        fk_map[c] = f"{ref_table}.{ref_col}"

                cols = []
                for col in insp.get_columns(tname):
                    cname = col["name"]
                    cols.append(
                        {
                            "name": cname,
                            "type": str(col["type"]),
                            "nullable": bool(col.get("nullable", True)),
                            "primary_key": cname in pk_cols,
                            "foreign_key": fk_map.get(cname),
                        }
                    )

                safe_table = tname.replace('"', "").replace("`", "")
                quote_char = "`" if self.dialect == "mysql" else '"'
                row_count = conn.execute(
                    text(f"SELECT COUNT(*) FROM {quote_char}{safe_table}{quote_char}")
                ).scalar()

                sample_res = conn.execute(
                    text(f"SELECT * FROM {quote_char}{safe_table}{quote_char} LIMIT 3")
                )
                sample_cols = list(sample_res.keys())
                sample_rows = [
                    {k: _serialize_value(v) for k, v in zip(sample_cols, r)}
                    for r in sample_res.fetchall()
                ]

                tables.append(
                    {
                        "name": tname,
                        "row_count": int(row_count or 0),
                        "columns": cols,
                        "sample_rows": sample_rows,
                    }
                )

        return {
            "connection": self.connection_summary(),
            "tables": tables,
        }

    def get_schema_ddl_text(self) -> str:
        overview = self.get_schema_overview()
        lines: list[str] = []
        for tbl in overview["tables"]:
            col_defs = []
            for c in tbl["columns"]:
                tags = []
                if c["primary_key"]:
                    tags.append("PK")
                if c["foreign_key"]:
                    tags.append(f"FK -> {c['foreign_key']}")
                tag_str = f" [{', '.join(tags)}]" if tags else ""
                col_defs.append(f"  {c['name']} {c['type']}{tag_str}")
            lines.append(f"TABLE {tbl['name']} ({tbl['row_count']} rows):")
            lines.extend(col_defs)
            if tbl["sample_rows"]:
                lines.append(f"  Sample row: {tbl['sample_rows'][0]}")
            lines.append("")
        return "\n".join(lines)

    def validate_read_only_sql(self, sql: str) -> str:
        cleaned = (sql or "").strip()
        if not cleaned:
            raise ValueError("SQL query is empty.")

        statements = [s.strip() for s in sqlparse.split(cleaned) if s.strip()]
        if len(statements) > 1:
            raise ValueError("Only single-statement read-only SQL queries are allowed.")

        stmt_text = statements[0].rstrip(";").strip()
        parsed = sqlparse.parse(stmt_text)
        if not parsed:
            raise ValueError("Could not parse SQL statement.")

        first_token = None
        for tok in parsed[0].tokens:
            if not tok.is_whitespace and tok.ttype not in (sqlparse.tokens.Comment.Single, sqlparse.tokens.Comment.Multiline):
                first_token = tok.value.upper()
                break

        if first_token not in ALLOWED_LEADING_KEYWORDS:
            raise ValueError(
                f"Only read-only queries ({', '.join(sorted(ALLOWED_LEADING_KEYWORDS))}) are permitted. Got '{first_token}'."
            )

        upper_no_strings = re.sub(r"'[^']*'|\"[^\"]*\"", " ", stmt_text).upper()
        for kw in FORBIDDEN_SQL_KEYWORDS:
            if re.search(rf"\b{re.escape(kw)}\b", upper_no_strings):
                raise ValueError(f"Disallowed SQL keyword detected: {kw}")

        return stmt_text

    def execute_sql(self, sql: str, limit: int = 500) -> dict[str, Any]:
        assert self.engine is not None
        safe_sql = self.validate_read_only_sql(sql)

        start = time.perf_counter()
        with self.engine.connect() as conn:
            result = conn.execute(text(safe_sql))
            columns = list(result.keys())
            fetched = result.fetchmany(limit + 1)
            truncated = len(fetched) > limit
            rows_raw = fetched[:limit]
            rows = [
                {col: _serialize_value(val) for col, val in zip(columns, row)}
                for row in rows_raw
            ]
        elapsed_ms = round((time.perf_counter() - start) * 1000, 2)

        return {
            "sql": safe_sql,
            "columns": columns,
            "rows": rows,
            "row_count": len(rows),
            "truncated": truncated,
            "execution_ms": elapsed_ms,
            "dialect": self.dialect,
        }

    def get_dashboard_metrics(self) -> dict[str, Any]:
        """Compute live KPI cards and multi-chart metrics for the interactive dashboard."""
        assert self.engine is not None
        month_expr = (
            "DATE_FORMAT(order_date, '%Y-%m')"
            if self.dialect == "mysql"
            else "strftime('%Y-%m', order_date)"
        )

        # Check whether the standard ecommerce tables exist (in case user connected custom MySQL DB)
        insp = inspect(self.engine)
        existing_tables = set(insp.get_table_names())
        required_tables = {"customers", "products", "orders", "order_items"}
        if not required_tables.issubset(existing_tables):
            overview = self.get_schema_overview()
            total_rows = sum(t["row_count"] for t in overview["tables"])
            return {
                "custom_schema": True,
                "kpis": {
                    "total_tables": len(overview["tables"]),
                    "total_rows": total_rows,
                },
                "tables": [
                    {"name": t["name"], "row_count": t["row_count"], "columns": len(t["columns"])}
                    for t in overview["tables"]
                ],
                "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
            }

        with self.engine.connect() as conn:
            kpi_row = conn.execute(
                text(
                    """
                    SELECT
                        COALESCE(SUM(CASE WHEN status NOT IN ('Cancelled', 'Refunded') THEN total_amount ELSE 0 END), 0) AS total_revenue,
                        COUNT(*) AS total_orders,
                        COALESCE(AVG(CASE WHEN status NOT IN ('Cancelled', 'Refunded') THEN total_amount END), 0) AS avg_order_value,
                        COUNT(DISTINCT customer_id) AS active_customers,
                        ROUND(100.0 * SUM(CASE WHEN status IN ('Delivered', 'Shipped') THEN 1 ELSE 0 END) / NULLIF(COUNT(*), 0), 1) AS fulfillment_rate
                    FROM orders
                    """
                )
            ).mappings().first()

            open_tickets = 0
            if "support_tickets" in existing_tables:
                open_tickets = conn.execute(
                    text("SELECT COUNT(*) FROM support_tickets WHERE status IN ('Open', 'In Progress')")
                ).scalar() or 0

            monthly = conn.execute(
                text(
                    f"""
                    SELECT
                        {month_expr} AS month,
                        ROUND(SUM(CASE WHEN status NOT IN ('Cancelled', 'Refunded') THEN total_amount ELSE 0 END), 2) AS revenue,
                        COUNT(*) AS orders,
                        ROUND(AVG(CASE WHEN status NOT IN ('Cancelled', 'Refunded') THEN total_amount END), 2) AS avg_order
                    FROM orders
                    GROUP BY {month_expr}
                    ORDER BY month ASC
                    """
                )
            ).mappings().all()

            by_category = conn.execute(
                text(
                    """
                    SELECT
                        p.category AS category,
                        ROUND(SUM(oi.line_total), 2) AS revenue,
                        SUM(oi.quantity) AS units_sold
                    FROM order_items oi
                    JOIN products p ON oi.product_id = p.product_id
                    JOIN orders o ON oi.order_id = o.order_id
                    WHERE o.status NOT IN ('Cancelled', 'Refunded')
                    GROUP BY p.category
                    ORDER BY revenue DESC
                    """
                )
            ).mappings().all()

            by_channel = conn.execute(
                text(
                    """
                    SELECT
                        sales_channel AS channel,
                        ROUND(SUM(total_amount), 2) AS revenue,
                        COUNT(*) AS orders
                    FROM orders
                    WHERE status NOT IN ('Cancelled', 'Refunded')
                    GROUP BY sales_channel
                    ORDER BY revenue DESC
                    """
                )
            ).mappings().all()

            by_status = conn.execute(
                text(
                    """
                    SELECT
                        status,
                        COUNT(*) AS order_count,
                        ROUND(SUM(total_amount), 2) AS total_amount
                    FROM orders
                    GROUP BY status
                    ORDER BY order_count DESC
                    """
                )
            ).mappings().all()

            top_customers = conn.execute(
                text(
                    """
                    SELECT
                        c.full_name,
                        c.segment,
                        c.country,
                        COUNT(o.order_id) AS order_count,
                        ROUND(SUM(o.total_amount), 2) AS total_spent
                    FROM customers c
                    JOIN orders o ON c.customer_id = o.customer_id
                    WHERE o.status NOT IN ('Cancelled', 'Refunded')
                    GROUP BY c.customer_id, c.full_name, c.segment, c.country
                    ORDER BY total_spent DESC
                    LIMIT 8
                    """
                )
            ).mappings().all()

            campaigns = []
            if "marketing_campaigns" in existing_tables:
                campaigns = [
                    {k: _serialize_value(v) for k, v in dict(r).items()}
                    for r in conn.execute(
                        text(
                            """
                            SELECT
                                campaign_name,
                                channel,
                                spend,
                                attributed_revenue,
                                ROUND(attributed_revenue / NULLIF(spend, 0), 2) AS roas,
                                conversions
                            FROM marketing_campaigns
                            ORDER BY attributed_revenue DESC
                            """
                        )
                    ).mappings().all()
                ]

            recent_orders = conn.execute(
                text(
                    """
                    SELECT
                        o.order_id,
                        c.full_name AS customer_name,
                        c.country,
                        o.order_date,
                        o.status,
                        o.sales_channel,
                        o.payment_method,
                        o.total_amount
                    FROM orders o
                    JOIN customers c ON o.customer_id = c.customer_id
                    ORDER BY o.order_date DESC
                    LIMIT 10
                    """
                )
            ).mappings().all()

        return {
            "custom_schema": False,
            "kpis": {
                "total_revenue": round(float(kpi_row["total_revenue"] or 0), 2),
                "total_orders": int(kpi_row["total_orders"] or 0),
                "avg_order_value": round(float(kpi_row["avg_order_value"] or 0), 2),
                "active_customers": int(kpi_row["active_customers"] or 0),
                "fulfillment_rate": float(kpi_row["fulfillment_rate"] or 0),
                "open_tickets": int(open_tickets),
            },
            "monthly_revenue": [{k: _serialize_value(v) for k, v in dict(r).items()} for r in monthly],
            "category_revenue": [{k: _serialize_value(v) for k, v in dict(r).items()} for r in by_category],
            "channel_breakdown": [{k: _serialize_value(v) for k, v in dict(r).items()} for r in by_channel],
            "order_status": [{k: _serialize_value(v) for k, v in dict(r).items()} for r in by_status],
            "top_customers": [{k: _serialize_value(v) for k, v in dict(r).items()} for r in top_customers],
            "campaigns": campaigns,
            "recent_orders": [{k: _serialize_value(v) for k, v in dict(r).items()} for r in recent_orders],
            "timestamp": datetime.datetime.now().isoformat(timespec="seconds"),
        }
