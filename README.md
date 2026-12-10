# QueryPulse AI — Natural Language to SQL & Live Interactive JS Dashboard

An AI-powered **English-to-SQL Query Generator** and **Live Interactive Analytics Dashboard** built with **Python, FastAPI, LangChain, MySQL (plus built-in Demo DB), and Vanilla JavaScript**.

## Dashboard Preview

![QueryPulse AI Dashboard](screeshots/dashboard.png)

## Features
- **LangChain Multi-Provider SQL Engine**: Supports **OpenAI**, **Google Gemini**, **Anthropic Claude**, **Ollama (Local LLM)**, and a built-in **Demo Smart Engine** (zero API key required).
- **MySQL + Instant Demo Database**: Connect to any live **MySQL** server from the UI or `.env`, or run immediately against the auto-seeded `data/demo_analytics.db` (matching `mysql_seed.sql`).
- **Read-Only SQL Guardrails**: Uses `sqlparse` and keyword validation to permit only safe read-only `SELECT` / `WITH` / `SHOW` / `DESCRIBE` / `EXPLAIN` queries.
- **Interactive JS Studio**:
  - Natural-language prompt input (`Ctrl+Enter`) with follow-up question suggestions
  - Editable SQL editor (`Ctrl+Shift+Enter` to run), SQL formatter, and copy button
  - Interactive SVG Charts (`Bar`, `Line`, `Area`, `Pie/Donut`, `Scatter`) with dynamic X/Y axis switching, hover tooltips, and SVG export
  - Searchable, sortable Data Grid with CSV & JSON export
- **Live Interactive Dashboard**:
  - Auto-refreshing KPI cards (`Off`, `5s`, `15s`, `30s`)
  - Multi-chart telemetry (monthly revenue trend, category breakdown, channel share, order status, campaign ROAS)
  - **Pin to Dashboard**: Pin any AI-generated or custom SQL query from the Studio as a live auto-refreshing widget.

## Quick Start

1. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

2. **(Optional) Configure `.env` for MySQL or LLM API keys**:
   ```bash
   copy .env.example .env
   ```

3. **(Optional) Seed a MySQL database**:
   ```bash
   mysql -u root -p < mysql_seed.sql
   ```

4. **Start the server**:
   ```bash
   python -m uvicorn backend.app:app --reload --port 8000 or
   uvicorn backend.app:app --reload --port 8000
   ```
   Open [http://127.0.0.1:8000](http://127.0.0.1:8000) in your browser.

5. **Run tests**:
   ```bash
   pytest -v
   ```
