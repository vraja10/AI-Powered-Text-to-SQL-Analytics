/* QueryPulse AI — Interactive JS Studio & Live Dashboard Controller */
(function () {
  const state = {
    view: "studio",
    schema: null,
    providers: [],
    llm: {
      provider: "demo",
      model: "",
      apiKey: "",
      ollamaUrl: "http://localhost:11434",
    },
    currentResult: null,
    currentChart: { type: "bar", x: null, y: [], title: "" },
    currentQuestion: "",
    sortCol: null,
    sortAsc: true,
    dashTimer: null,
    dashFilter: null, // { type: 'category', value: '...' }
    lastMetrics: null,
  };

  const $ = (id) => document.getElementById(id);

  function showToast(message, kind = "info") {
    const stack = $("toastStack");
    const div = document.createElement("div");
    div.className = `toast ${kind}`;
    div.textContent = message;
    stack.appendChild(div);
    setTimeout(() => div.remove(), 3800);
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Request failed (${res.status})`);
    }
    return data;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  /* ---------------- View & Navigation ---------------- */
  function switchView(viewName) {
    state.view = viewName;
    document.querySelectorAll(".mode-tab").forEach((btn) => {
      const active = btn.dataset.view === viewName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", String(active));
    });
    $("studioView").classList.toggle("active", viewName === "studio");
    $("dashboardView").classList.toggle("active", viewName === "dashboard");

    if (viewName === "dashboard") {
      loadDashboardMetrics();
    } else if (state.currentResult) {
      renderStudioChart();
    }
  }

  /* ---------------- Schema Explorer ---------------- */
  async function loadSchema() {
    try {
      const data = await api("/api/schema");
      state.schema = data;
      updateConnectionUI(data.connection);
      renderSchemaTree();
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  function updateConnectionUI(conn) {
    if (!conn) return;
    $("dbStatusLabel").textContent = conn.label;
    $("dialectBadge").textContent = conn.dialect;
  }

  function renderSchemaTree() {
    const host = $("schemaTree");
    const filter = ($("schemaSearchInput").value || "").trim().toLowerCase();
    const tables = state.schema?.tables || [];

    if (!tables.length) {
      host.innerHTML = '<div class="muted-text small">No tables found.</div>';
      return;
    }

    host.innerHTML = "";
    tables.forEach((tbl, idx) => {
      const matchesTable = tbl.name.toLowerCase().includes(filter);
      const matchingCols = tbl.columns.filter((c) => c.name.toLowerCase().includes(filter));
      if (filter && !matchesTable && !matchingCols.length) return;

      const card = document.createElement("div");
      card.className = `schema-table-card ${idx < 2 || filter ? "open" : ""}`;

      const head = document.createElement("div");
      head.className = "schema-table-head";
      head.innerHTML = `
        <span>${escapeHtml(tbl.name)}</span>
        <span class="badge-tag subtle">${tbl.row_count}</span>
      `;
      head.addEventListener("click", () => card.classList.toggle("open"));

      const previewBtn = document.createElement("button");
      previewBtn.className = "text-btn";
      previewBtn.textContent = "Preview";
      previewBtn.title = `Run SELECT * FROM ${tbl.name} LIMIT 25`;
      previewBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        $("sqlEditor").value = `SELECT * FROM ${tbl.name} LIMIT 25`;
        state.currentQuestion = `Preview of ${tbl.name}`;
        runSqlEditor();
        switchView("studio");
      });
      head.appendChild(previewBtn);

      const colsWrap = document.createElement("div");
      colsWrap.className = "schema-cols";
      (filter && !matchesTable ? matchingCols : tbl.columns).forEach((col) => {
        const row = document.createElement("div");
        row.className = "schema-col-row";
        row.title = "Click to insert column name into prompt";
        const badges = `${col.primary_key ? '<span class="pk-badge">PK</span>' : ""}${col.foreign_key ? '<span class="fk-badge">FK</span>' : ""}`;
        row.innerHTML = `
          <span>${escapeHtml(col.name)}${badges}</span>
          <span class="col-type">${escapeHtml(col.type)}</span>
        `;
        row.addEventListener("click", () => {
          const inp = $("questionInput");
          inp.value = inp.value ? `${inp.value} ${col.name}` : `Show ${tbl.name} grouped by ${col.name}`;
          inp.focus();
        });
        colsWrap.appendChild(row);
      });

      card.appendChild(head);
      card.appendChild(colsWrap);
      host.appendChild(card);
    });
  }

  /* ---------------- History ---------------- */
  async function loadHistory() {
    try {
      const data = await api("/api/history");
      const list = $("historyList");
      list.innerHTML = "";
      if (!data.items.length) {
        list.innerHTML = '<div class="muted-text small">No query history yet.</div>';
        return;
      }
      data.items.forEach((item) => {
        const div = document.createElement("div");
        div.className = "history-item";
        div.innerHTML = `
          <div class="history-q">${escapeHtml(item.question)}</div>
          <div class="history-meta">
            <span>${escapeHtml(item.provider)} &bull; ${item.row_count ?? "-"} rows</span>
            <span>${escapeHtml((item.timestamp || "").slice(11, 19))}</span>
          </div>
        `;
        div.addEventListener("click", () => {
          $("questionInput").value = item.question;
          $("sqlEditor").value = item.sql;
          state.currentQuestion = item.question;
          runSqlEditor();
          switchView("studio");
        });
        list.appendChild(div);
      });
    } catch (err) {
      console.error(err);
    }
  }

  /* ---------------- LLM Generation & SQL Execution ---------------- */
  async function generateAndRun() {
    const question = $("questionInput").value.trim();
    if (!question) {
      showToast("Please enter an English question first.", "err");
      return;
    }

    const btn = $("generateBtn");
    btn.disabled = true;
    btn.querySelector(".btn-label").textContent = "Generating...";
    $("sqlErrorBox").classList.add("hidden");

    try {
      const data = await api("/api/generate-sql", {
        method: "POST",
        body: JSON.stringify({
          question,
          provider: state.llm.provider,
          model: state.llm.model,
          api_key: state.llm.apiKey,
          ollama_base_url: state.llm.ollamaUrl,
          auto_execute: true,
        }),
      });

      const gen = data.generated;
      state.currentQuestion = question;
      $("sqlEditor").value = gen.sql || "";
      $("genModeBadge").textContent = gen.mode === "langchain_llm" ? `LangChain • ${gen.provider}` : "Demo Smart Engine";

      $("explanationBox").classList.remove("hidden");
      $("explanationText").textContent = gen.explanation || "";

      const followRow = $("followUpsRow");
      followRow.innerHTML = "";
      (gen.follow_ups || []).forEach((fq) => {
        const chip = document.createElement("button");
        chip.className = "chip-btn";
        chip.textContent = fq;
        chip.addEventListener("click", () => {
          $("questionInput").value = fq;
          generateAndRun();
        });
        followRow.appendChild(chip);
      });

      if (data.execution_error) {
        $("sqlErrorBox").textContent = `Execution error: ${data.execution_error}`;
        $("sqlErrorBox").classList.remove("hidden");
      } else if (data.execution) {
        applyExecutionResult(data.execution, gen.chart);
      }

      loadHistory();
    } catch (err) {
      $("sqlErrorBox").textContent = err.message;
      $("sqlErrorBox").classList.remove("hidden");
      showToast(err.message, "err");
    } finally {
      btn.disabled = false;
      btn.querySelector(".btn-label").textContent = "Generate & Run";
    }
  }

  async function runSqlEditor() {
    const sql = $("sqlEditor").value.trim();
    if (!sql) {
      showToast("SQL editor is empty.", "err");
      return;
    }
    $("sqlErrorBox").classList.add("hidden");
    try {
      const data = await api("/api/execute-sql", {
        method: "POST",
        body: JSON.stringify({
          sql,
          question: state.currentQuestion || "Custom SQL Query",
          save_history: true,
        }),
      });
      applyExecutionResult(data.execution, data.chart);
      loadHistory();
    } catch (err) {
      $("sqlErrorBox").textContent = err.message;
      $("sqlErrorBox").classList.remove("hidden");
      showToast(err.message, "err");
    }
  }

  function applyExecutionResult(execution, suggestedChart) {
    state.currentResult = execution;
    state.sortCol = null;
    state.sortAsc = true;
    $("tableFilterInput").value = "";

    const truncNote = execution.truncated ? " (capped at limit)" : "";
    $("resultStats").textContent = `${execution.row_count} rows${truncNote} • ${execution.execution_ms} ms`;
    $("pinWidgetBtn").classList.remove("hidden");

    populateChartSelectors(execution, suggestedChart);
    renderStudioChart();
    renderStudioTable();
  }

  function populateChartSelectors(execution, suggested) {
    const cols = execution.columns || [];
    const rows = execution.rows || [];
    const xSel = $("chartXSelect");
    const ySel = $("chartYSelect");
    xSel.innerHTML = "";
    ySel.innerHTML = "";

    cols.forEach((c) => {
      const o1 = document.createElement("option");
      o1.value = c;
      o1.textContent = c;
      xSel.appendChild(o1);

      const o2 = document.createElement("option");
      o2.value = c;
      o2.textContent = c;
      ySel.appendChild(o2);
    });

    const numericCols = cols.filter((c) =>
      rows.some((r) => typeof r[c] === "number" && !Number.isNaN(r[c]))
    );

    const chartType = suggested?.type && suggested.type !== "table" ? suggested.type : "bar";
    $("chartTypeSelect").value = chartType;

    const chosenX = suggested?.x && cols.includes(suggested.x) ? suggested.x : cols[0] || "";
    const chosenY =
      suggested?.y?.length && cols.includes(suggested.y[0])
        ? suggested.y[0]
        : numericCols[0] || cols[1] || cols[0] || "";

    xSel.value = chosenX;
    ySel.value = chosenY;

    state.currentChart = {
      type: chartType,
      x: chosenX,
      y: chosenY ? [chosenY] : [],
      title: suggested?.title || state.currentQuestion || "Query Result",
    };
  }

  function renderStudioChart() {
    if (!state.currentResult) return;
    const type = $("chartTypeSelect").value;
    const x = $("chartXSelect").value;
    const yVal = $("chartYSelect").value;
    const y = yVal ? [yVal] : [];
    state.currentChart = { ...state.currentChart, type, x, y };

    window.InteractiveCharts.renderChart($("studioChartContainer"), {
      type,
      rows: state.currentResult.rows,
      x,
      y,
    });
  }

  function renderStudioTable() {
    const host = $("studioTableContainer");
    const res = state.currentResult;
    if (!res || !res.columns.length) {
      host.innerHTML = '<div class="empty-state">No rows returned.</div>';
      return;
    }

    const filterText = ($("tableFilterInput").value || "").trim().toLowerCase();
    let rows = res.rows.filter((r) => {
      if (!filterText) return true;
      return res.columns.some((c) => String(r[c] ?? "").toLowerCase().includes(filterText));
    });

    if (state.sortCol) {
      const col = state.sortCol;
      const dir = state.sortAsc ? 1 : -1;
      rows = [...rows].sort((a, b) => {
        const va = a[col];
        const vb = b[col];
        if (va == null) return 1;
        if (vb == null) return -1;
        if (typeof va === "number" && typeof vb === "number") return (va - vb) * dir;
        return String(va).localeCompare(String(vb)) * dir;
      });
    }

    renderTableInto(host, res.columns, rows, (col) => {
      if (state.sortCol === col) {
        state.sortAsc = !state.sortAsc;
      } else {
        state.sortCol = col;
        state.sortAsc = true;
      }
      renderStudioTable();
    });
  }

  function renderTableInto(container, columns, rows, onSortClick = null) {
    if (!rows.length) {
      container.innerHTML = '<div class="empty-state">No matching rows.</div>';
      return;
    }
    const table = document.createElement("table");
    table.className = "data-table";

    const thead = document.createElement("thead");
    const trHead = document.createElement("tr");
    columns.forEach((col) => {
      const th = document.createElement("th");
      const arrow = state.sortCol === col && onSortClick ? (state.sortAsc ? " ▲" : " ▼") : "";
      th.textContent = col + arrow;
      if (onSortClick) {
        th.addEventListener("click", () => onSortClick(col));
      }
      trHead.appendChild(th);
    });
    thead.appendChild(trHead);

    const tbody = document.createElement("tbody");
    rows.forEach((row) => {
      const tr = document.createElement("tr");
      columns.forEach((col) => {
        const td = document.createElement("td");
        const val = row[col];
        if (col === "status" && typeof val === "string") {
          const cls = `status-${val.toLowerCase().replace(/\s+/g, "-")}`;
          td.innerHTML = `<span class="status-badge ${cls}">${escapeHtml(val)}</span>`;
        } else if (typeof val === "number") {
          td.className = "num-cell";
          td.textContent = val.toLocaleString(undefined, { maximumFractionDigits: 2 });
        } else {
          td.textContent = val ?? "NULL";
        }
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });

    table.appendChild(thead);
    table.appendChild(tbody);
    container.innerHTML = "";
    container.appendChild(table);
  }

  /* ---------------- Live Dashboard ---------------- */
  async function loadDashboardMetrics() {
    try {
      const data = await api("/api/dashboard/metrics");
      state.lastMetrics = data;
      $("dashboardTimestamp").textContent = data.timestamp || new Date().toLocaleTimeString();

      if (data.custom_schema) {
        renderCustomSchemaDashboard(data);
        return;
      }

      $("dashboardChartsGrid").classList.remove("hidden");
      renderKPIs(data.kpis);
      renderDashboardCharts(data);
      renderPinnedWidgets(data.pinned_widgets || []);

      renderTableInto(
        $("dashTopCustomersTable"),
        ["full_name", "segment", "country", "order_count", "total_spent"],
        data.top_customers || []
      );
      renderTableInto(
        $("dashRecentOrdersTable"),
        ["order_id", "customer_name", "status", "sales_channel", "total_amount", "order_date"],
        data.recent_orders || []
      );
    } catch (err) {
      showToast(`Dashboard refresh error: ${err.message}`, "err");
    }
  }

  function renderCustomSchemaDashboard(data) {
    $("dashboardChartsGrid").classList.add("hidden");
    $("kpiGrid").innerHTML = `
      <div class="kpi-card"><span class="kpi-label">Connected Tables</span><span class="kpi-value">${data.kpis.total_tables}</span><span class="kpi-sub">Custom MySQL Schema</span></div>
      <div class="kpi-card"><span class="kpi-label">Total Rows</span><span class="kpi-value">${data.kpis.total_rows.toLocaleString()}</span><span class="kpi-sub">Live Introspected</span></div>
    `;
    renderPinnedWidgets(data.pinned_widgets || []);
    renderTableInto($("dashTopCustomersTable"), ["name", "row_count", "columns"], data.tables || []);
    $("dashRecentOrdersTable").innerHTML = '<div class="empty-state">Pin queries from AI SQL Studio to populate live charts for your custom MySQL schema.</div>';
  }

  function renderKPIs(kpis) {
    const cards = [
      { label: "Total Revenue", val: "$" + window.InteractiveCharts.formatNumber(kpis.total_revenue), sub: "Completed & active orders" },
      { label: "Total Orders", val: kpis.total_orders.toLocaleString(), sub: "Across all channels" },
      { label: "Avg Order Value", val: "$" + kpis.avg_order_value.toLocaleString(undefined, { maximumFractionDigits: 2 }), sub: "Net basket size" },
      { label: "Active Customers", val: kpis.active_customers.toLocaleString(), sub: "Unique buyers" },
      { label: "Fulfillment Rate", val: `${kpis.fulfillment_rate}%`, sub: "Delivered + Shipped" },
      { label: "Open Tickets", val: kpis.open_tickets.toLocaleString(), sub: "Active support queue" },
    ];
    $("kpiGrid").innerHTML = cards
      .map(
        (c) => `
      <div class="kpi-card">
        <span class="kpi-label">${c.label}</span>
        <span class="kpi-value">${c.val}</span>
        <span class="kpi-sub">${c.sub}</span>
      </div>`
      )
      .join("");
  }

  function renderDashboardCharts(data) {
    window.InteractiveCharts.renderChart($("dashMonthlyChart"), {
      type: "area",
      rows: data.monthly_revenue || [],
      x: "month",
      y: ["revenue"],
    });

    window.InteractiveCharts.renderChart($("dashCategoryChart"), {
      type: "bar",
      rows: data.category_revenue || [],
      x: "category",
      y: ["revenue"],
      highlightX: state.dashFilter?.type === "category" ? state.dashFilter.value : null,
      onSelect: (category) => {
        if (state.dashFilter?.value === category) {
          clearDashboardFilter();
        } else {
          state.dashFilter = { type: "category", value: category };
          $("activeFilterBadge").classList.remove("hidden");
          $("activeFilterText").textContent = `Category = ${category}`;
          renderDashboardCharts(data);
          showToast(`Selected category: ${category}`, "ok");
        }
      },
    });

    window.InteractiveCharts.renderChart($("dashChannelChart"), {
      type: "pie",
      rows: data.channel_breakdown || [],
      x: "channel",
      y: ["revenue"],
    });

    window.InteractiveCharts.renderChart($("dashStatusChart"), {
      type: "bar",
      rows: data.order_status || [],
      x: "status",
      y: ["order_count"],
    });

    window.InteractiveCharts.renderChart($("dashCampaignChart"), {
      type: "bar",
      rows: data.campaigns || [],
      x: "campaign_name",
      y: ["attributed_revenue", "spend"],
    });
  }

  function clearDashboardFilter() {
    state.dashFilter = null;
    $("activeFilterBadge").classList.add("hidden");
    if (state.lastMetrics) renderDashboardCharts(state.lastMetrics);
  }

  function renderPinnedWidgets(widgets) {
    const grid = $("pinnedWidgetsGrid");
    grid.innerHTML = "";
    if (!widgets.length) {
      grid.innerHTML = '<div class="card muted-text">No pinned widgets yet. Generate a query in AI SQL Studio and click "Pin to Dashboard".</div>';
      return;
    }

    widgets.forEach((w) => {
      const card = document.createElement("div");
      card.className = "card dash-card";

      const head = document.createElement("div");
      head.className = "panel-header";
      head.innerHTML = `
        <div>
          <h3>${escapeHtml(w.title)}</h3>
          <span class="muted-text small">${w.data ? `${w.data.row_count} rows • ${w.data.execution_ms} ms` : "Error"}</span>
        </div>
        <div class="panel-actions">
          <button class="ghost-btn open-studio-btn">Open</button>
          <button class="text-btn danger unpin-btn">Unpin</button>
        </div>
      `;

      head.querySelector(".open-studio-btn").addEventListener("click", () => {
        $("questionInput").value = w.question || w.title;
        $("sqlEditor").value = w.sql;
        state.currentQuestion = w.title;
        switchView("studio");
        runSqlEditor();
      });

      head.querySelector(".unpin-btn").addEventListener("click", async () => {
        await api(`/api/pinned/${w.id}`, { method: "DELETE" });
        showToast("Widget unpinned.", "ok");
        loadDashboardMetrics();
      });

      const host = document.createElement("div");
      host.className = "chart-host-md";

      card.appendChild(head);
      card.appendChild(host);
      grid.appendChild(card);

      if (w.data && w.data.rows.length) {
        const xCol = w.x || w.data.columns[0];
        const yCols = w.y?.length ? w.y : [w.data.columns[1] || w.data.columns[0]];
        window.InteractiveCharts.renderChart(host, {
          type: w.chart_type || "bar",
          rows: w.data.rows,
          x: xCol,
          y: yCols,
        });
      } else {
        host.innerHTML = `<div class="empty-state">${escapeHtml(w.error || "No data returned.")}</div>`;
      }
    });
  }

  async function pinCurrentQuery() {
    if (!state.currentResult) return;
    const sql = $("sqlEditor").value.trim();
    const title = (state.currentQuestion || "Pinned Query").slice(0, 80);
    try {
      await api("/api/pinned", {
        method: "POST",
        body: JSON.stringify({
          title,
          question: state.currentQuestion,
          sql,
          chart_type: $("chartTypeSelect").value,
          x: $("chartXSelect").value,
          y: [$("chartYSelect").value],
        }),
      });
      showToast("Pinned to Live Dashboard!", "ok");
    } catch (err) {
      showToast(err.message, "err");
    }
  }

  /* ---------------- Exports & SQL Formatting ---------------- */
  function formatSqlText() {
    const raw = $("sqlEditor").value;
    if (!raw.trim()) return;
    const keywords = ["SELECT", "FROM", "WHERE", "JOIN", "LEFT JOIN", "RIGHT JOIN", "INNER JOIN", "GROUP BY", "ORDER BY", "HAVING", "LIMIT", "UNION"];
    let formatted = raw.replace(/\s+/g, " ").trim();
    keywords.forEach((kw) => {
      const re = new RegExp(`\\s+(${kw})\\b`, "gi");
      formatted = formatted.replace(re, `\n$1`);
    });
    $("sqlEditor").value = formatted;
  }

  function downloadBlob(content, filename, mime) {
    const blob = new Blob([content], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  function exportCsv() {
    const res = state.currentResult;
    if (!res) return;
    const escapeCsv = (v) => `"${String(v ?? "").replace(/"/g, '""')}"`;
    const lines = [res.columns.map(escapeCsv).join(",")];
    res.rows.forEach((r) => lines.push(res.columns.map((c) => escapeCsv(r[c])).join(",")));
    downloadBlob(lines.join("\n"), "query_results.csv", "text/csv;charset=utf-8");
  }

  function exportJson() {
    if (!state.currentResult) return;
    downloadBlob(JSON.stringify(state.currentResult.rows, null, 2), "query_results.json", "application/json");
  }

  function exportChartSvg() {
    const svg = $("studioChartContainer").querySelector("svg");
    if (!svg) return;
    const serializer = new XMLSerializer();
    downloadBlob(serializer.serializeToString(svg), "chart.svg", "image/svg+xml");
  }

  /* ---------------- Modals & Auto-Refresh ---------------- */
  async function loadProviders() {
    try {
      const data = await api("/api/providers");
      state.providers = data.providers || [];
      if (data.default_provider) {
        state.llm.provider = data.default_provider;
      }
      updateLlmBadge();
    } catch (err) {
      console.error(err);
    }
  }

  function updateLlmBadge() {
    const prov = state.providers.find((p) => p.id === state.llm.provider);
    $("llmProviderBadge").textContent = state.llm.provider.toUpperCase();
    $("llmModelLabel").textContent = state.llm.model || prov?.default_model || "default";
  }

  function syncLlmModalFields() {
    const pId = $("llmProviderSelect").value;
    const prov = state.providers.find((p) => p.id === pId);
    $("llmModelInput").placeholder = prov?.default_model || "default";
    $("llmApiKeyWrap").classList.toggle("hidden", !prov?.requires_key);
    $("ollamaUrlWrap").classList.toggle("hidden", pId !== "ollama");
    $("envKeyHint").textContent = prov?.has_env_key ? "(configured in .env)" : "(enter key or set in .env)";
  }

  function setupAutoRefresh() {
    if (state.dashTimer) {
      clearInterval(state.dashTimer);
      state.dashTimer = null;
    }
    const ms = Number($("autoRefreshSelect").value);
    $("livePulse").classList.toggle("paused", ms === 0);
    if (ms > 0) {
      state.dashTimer = setInterval(() => {
        if (state.view === "dashboard") {
          loadDashboardMetrics();
        }
      }, ms);
    }
  }

  /* ---------------- Event Binding ---------------- */
  function bindEvents() {
    document.querySelectorAll(".mode-tab").forEach((btn) =>
      btn.addEventListener("click", () => switchView(btn.dataset.view))
    );

    $("sidebarToggleBtn").addEventListener("click", () =>
      $("sidebar").classList.toggle("collapsed")
    );

    document.querySelectorAll(".sidebar-tab").forEach((btn) =>
      btn.addEventListener("click", () => {
        document.querySelectorAll(".sidebar-tab").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const side = btn.dataset.side;
        $("sideSchemaPanel").classList.toggle("active", side === "schema");
        $("sideHistoryPanel").classList.toggle("active", side === "history");
      })
    );

    $("schemaSearchInput").addEventListener("input", renderSchemaTree);
    $("clearHistoryBtn").addEventListener("click", async () => {
      await api("/api/history", { method: "DELETE" });
      loadHistory();
      showToast("Query history cleared.", "ok");
    });

    $("generateBtn").addEventListener("click", generateAndRun);
    $("questionInput").addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.key === "Enter") {
        e.preventDefault();
        generateAndRun();
      }
    });

    document.querySelectorAll("#quickPrompts .chip-btn").forEach((btn) =>
      btn.addEventListener("click", () => {
        $("questionInput").value = btn.dataset.q;
        generateAndRun();
      })
    );

    $("runSqlBtn").addEventListener("click", runSqlEditor);
    $("sqlEditor").addEventListener("keydown", (e) => {
      if (e.ctrlKey && e.shiftKey && e.key === "Enter") {
        e.preventDefault();
        runSqlEditor();
      }
    });
    $("formatSqlBtn").addEventListener("click", formatSqlText);
    $("copySqlBtn").addEventListener("click", async () => {
      await navigator.clipboard.writeText($("sqlEditor").value);
      showToast("SQL copied to clipboard.", "ok");
    });

    document.querySelectorAll(".result-tab").forEach((btn) =>
      btn.addEventListener("click", () => {
        document.querySelectorAll(".result-tab").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const tab = btn.dataset.rtab;
        $("resultChartPane").classList.toggle("active", tab === "chart");
        $("resultTablePane").classList.toggle("active", tab === "table");
        if (tab === "chart") renderStudioChart();
      })
    );

    $("chartTypeSelect").addEventListener("change", renderStudioChart);
    $("chartXSelect").addEventListener("change", renderStudioChart);
    $("chartYSelect").addEventListener("change", renderStudioChart);
    $("tableFilterInput").addEventListener("input", renderStudioTable);
    $("exportCsvBtn").addEventListener("click", exportCsv);
    $("exportJsonBtn").addEventListener("click", exportJson);
    $("exportChartBtn").addEventListener("click", exportChartSvg);
    $("pinWidgetBtn").addEventListener("click", pinCurrentQuery);

    $("clearDashFilterBtn").addEventListener("click", clearDashboardFilter);
    $("autoRefreshSelect").addEventListener("change", setupAutoRefresh);
    $("manualRefreshBtn").addEventListener("click", () => {
      if (state.view === "dashboard") loadDashboardMetrics();
      else loadSchema();
      showToast("Refreshed live data.", "ok");
    });

    $("themeToggleBtn").addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") || "dark";
      document.documentElement.setAttribute("data-theme", cur === "dark" ? "light" : "dark");
      if (state.view === "dashboard" && state.lastMetrics) renderDashboardCharts(state.lastMetrics);
      else if (state.currentResult) renderStudioChart();
    });

    // Modals
    document.querySelectorAll(".modal-close").forEach((btn) =>
      btn.addEventListener("click", () => $(btn.dataset.close).classList.add("hidden"))
    );

    $("dbStatusBtn").addEventListener("click", () => {
      $("dbModalError").classList.add("hidden");
      $("dbModal").classList.remove("hidden");
    });

    document.querySelectorAll('input[name="dbType"]').forEach((r) =>
      r.addEventListener("change", (e) => {
        $("mysqlFields").classList.toggle("hidden", e.target.value !== "mysql");
      })
    );

    $("saveDbBtn").addEventListener("click", async () => {
      const dbType = document.querySelector('input[name="dbType"]:checked').value;
      $("dbModalError").classList.add("hidden");
      try {
        const res = await api("/api/connect", {
          method: "POST",
          body: JSON.stringify({
            db_type: dbType,
            mysql_host: $("mysqlHost").value.trim(),
            mysql_port: Number($("mysqlPort").value || 3306),
            mysql_user: $("mysqlUser").value.trim(),
            mysql_password: $("mysqlPassword").value,
            mysql_database: $("mysqlDatabase").value.trim(),
          }),
        });
        state.schema = res.schema;
        updateConnectionUI(res.connection);
        renderSchemaTree();
        $("dbModal").classList.add("hidden");
        showToast(`Connected: ${res.connection.label}`, "ok");
        if (state.view === "dashboard") loadDashboardMetrics();
      } catch (err) {
        $("dbModalError").textContent = err.message;
        $("dbModalError").classList.remove("hidden");
      }
    });

    $("llmConfigBtn").addEventListener("click", () => {
      $("llmProviderSelect").value = state.llm.provider;
      $("llmModelInput").value = state.llm.model;
      $("llmApiKeyInput").value = state.llm.apiKey;
      $("ollamaUrlInput").value = state.llm.ollamaUrl;
      syncLlmModalFields();
      $("llmModal").classList.remove("hidden");
    });

    $("llmProviderSelect").addEventListener("change", syncLlmModalFields);
    $("saveLlmBtn").addEventListener("click", () => {
      state.llm.provider = $("llmProviderSelect").value;
      state.llm.model = $("llmModelInput").value.trim();
      state.llm.apiKey = $("llmApiKeyInput").value.trim();
      state.llm.ollamaUrl = $("ollamaUrlInput").value.trim() || "http://localhost:11434";
      updateLlmBadge();
      $("llmModal").classList.add("hidden");
      showToast(`LLM provider set to ${state.llm.provider.toUpperCase()}`, "ok");
    });

    window.addEventListener("resize", () => {
      if (state.view === "dashboard" && state.lastMetrics && !state.lastMetrics.custom_schema) {
        renderDashboardCharts(state.lastMetrics);
      } else if (state.currentResult) {
        renderStudioChart();
      }
    });
  }

  /* ---------------- Bootstrap ---------------- */
  async function init() {
    bindEvents();
    setupAutoRefresh();
    await Promise.all([loadSchema(), loadProviders(), loadHistory()]);
    // Run an initial starter query so the Studio is alive immediately on load
    $("questionInput").value = "Show monthly revenue trend and order count";
    await generateAndRun();
  }

  init();
})();
