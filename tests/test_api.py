"""Integration tests for QueryPulse AI backend, SQL guardrails, and live dashboard API."""

from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)


def test_health_and_schema():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert "connection" in body

    schema_res = client.get("/api/schema")
    assert schema_res.status_code == 200
    tables = {t["name"] for t in schema_res.json()["tables"]}
    assert {"customers", "products", "orders", "order_items", "support_tickets", "marketing_campaigns"}.issubset(tables)


def test_generate_and_execute_demo_sql():
    res = client.post(
        "/api/generate-sql",
        json={
            "question": "Show monthly revenue trend and order count",
            "provider": "demo",
            "auto_execute": True,
        },
    )
    assert res.status_code == 200
    data = res.json()
    assert "SELECT" in data["generated"]["sql"].upper()
    assert data["execution"]["row_count"] >= 6
    assert "total_revenue" in data["execution"]["columns"]


def test_sql_guardrails_block_mutations():
    for dangerous in [
        "DROP TABLE orders",
        "DELETE FROM customers WHERE customer_id = 1",
        "SELECT * FROM orders; DROP TABLE orders",
        "UPDATE products SET unit_price = 0",
    ]:
        res = client.post("/api/execute-sql", json={"sql": dangerous})
        assert res.status_code == 400


def test_dashboard_metrics_and_pin_lifecycle():
    metrics_res = client.get("/api/dashboard/metrics")
    assert metrics_res.status_code == 200
    m = metrics_res.json()
    assert m["custom_schema"] is False
    assert m["kpis"]["total_orders"] > 0
    assert len(m["monthly_revenue"]) >= 6

    pin_res = client.post(
        "/api/pinned",
        json={
            "title": "Test Segment Breakdown",
            "question": "Revenue by segment",
            "sql": "SELECT segment, COUNT(*) AS cnt FROM customers GROUP BY segment",
            "chart_type": "bar",
            "x": "segment",
            "y": ["cnt"],
        },
    )
    assert pin_res.status_code == 200
    wid = pin_res.json()["widget"]["id"]

    del_res = client.delete(f"/api/pinned/{wid}")
    assert del_res.status_code == 200


def test_frontend_served():
    res = client.get("/")
    assert res.status_code == 200
    assert "QueryPulse AI" in res.text
