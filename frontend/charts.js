/* Interactive zero-dependency SVG charting engine with hover tooltips, click filters, and SVG export */
(function () {
  const PALETTE = [
    "#6366f1",
    "#22d3ee",
    "#10b981",
    "#f59e0b",
    "#ec4899",
    "#8b5cf6",
    "#14b8a6",
    "#f97316",
  ];

  const SVG_NS = "http://www.w3.org/2000/svg";

  function el(tag, attrs = {}, parent = null) {
    const node = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v !== undefined && v !== null) node.setAttribute(k, String(v));
    }
    if (parent) parent.appendChild(node);
    return node;
  }

  function formatNumber(n) {
    if (typeof n !== "number" || Number.isNaN(n)) return String(n ?? "");
    const abs = Math.abs(n);
    if (abs >= 1_000_000) return (n / 1_000_000).toFixed(2) + "M";
    if (abs >= 10_000) return (n / 1_000).toFixed(1) + "K";
    if (Number.isInteger(n)) return n.toLocaleString();
    return n.toLocaleString(undefined, { maximumFractionDigits: 2 });
  }

  function truncateLabel(text, max = 14) {
    const s = String(text ?? "");
    return s.length > max ? s.slice(0, max - 1) + "…" : s;
  }

  function showTooltip(evt, html) {
    const tip = document.getElementById("chartTooltip");
    if (!tip) return;
    tip.innerHTML = html;
    tip.classList.remove("hidden");
    const pad = 12;
    let x = evt.clientX + pad;
    let y = evt.clientY - 28;
    if (x + 220 > window.innerWidth) x = evt.clientX - 220;
    if (y < 8) y = evt.clientY + pad;
    tip.style.left = `${x}px`;
    tip.style.top = `${y}px`;
  }

  function hideTooltip() {
    const tip = document.getElementById("chartTooltip");
    if (tip) tip.classList.add("hidden");
  }

  function renderChart(container, config) {
    if (!container) return;
    const {
      type = "bar",
      rows = [],
      x = null,
      y = [],
      onSelect = null,
      highlightX = null,
    } = config || {};

    container.innerHTML = "";
    if (!rows.length || !x || !y.length) {
      container.innerHTML =
        '<div class="empty-state">No numeric chart series available for this result. Switch to Data Grid or adjust axes.</div>';
      return;
    }

    const rect = container.getBoundingClientRect();
    const width = Math.max(320, Math.floor(rect.width) || 560);
    const height = Math.max(210, Math.floor(rect.height) || 280);

    const svg = el(
      "svg",
      {
        viewBox: `0 0 ${width} ${height}`,
        width: "100%",
        height: "100%",
        style: "overflow:visible; display:block;",
      },
      container
    );

    const textColor = getComputedStyle(document.documentElement)
      .getPropertyValue("--text-muted")
      .trim() || "#94a3b8";
    const gridColor = "rgba(148,163,184,0.16)";

    if (type === "pie") {
      renderPie(svg, width, height, rows, x, y[0], textColor, onSelect, highlightX);
      return;
    }

    const padTop = y.length > 1 ? 30 : 18;
    const padBottom = 46;
    const padLeft = 58;
    const padRight = 18;
    const plotW = Math.max(60, width - padLeft - padRight);
    const plotH = Math.max(60, height - padTop - padBottom);

    // Legend for multi-series
    if (y.length > 1) {
      let lx = padLeft;
      y.forEach((series, idx) => {
        const g = el("g", {}, svg);
        el("rect", { x: lx, y: 6, width: 10, height: 10, rx: 3, fill: PALETTE[idx % PALETTE.length] }, g);
        const t = el(
          "text",
          { x: lx + 15, y: 15, fill: textColor, "font-size": 11, "font-weight": 600 },
          g
        );
        t.textContent = series;
        lx += series.length * 7 + 34;
      });
    }

    if (type === "scatter") {
      renderScatter(svg, rows, x, y[0], padLeft, padTop, plotW, plotH, textColor, gridColor);
      return;
    }

    const categories = rows.map((r) => String(r[x] ?? ""));
    let maxVal = 0;
    rows.forEach((r) => {
      y.forEach((col) => {
        const v = Number(r[col]);
        if (!Number.isNaN(v) && v > maxVal) maxVal = v;
      });
    });
    if (maxVal <= 0) maxVal = 10;
    maxVal = maxVal * 1.12;

    // Horizontal grid lines & Y ticks
    const ticks = 4;
    for (let i = 0; i <= ticks; i++) {
      const ratio = i / ticks;
      const py = padTop + plotH - ratio * plotH;
      el("line", { x1: padLeft, y1: py, x2: padLeft + plotW, y2: py, stroke: gridColor, "stroke-dasharray": i === 0 ? "" : "3,3" }, svg);
      const lbl = el(
        "text",
        { x: padLeft - 8, y: py + 4, fill: textColor, "font-size": 10.5, "text-anchor": "end" },
        svg
      );
      lbl.textContent = formatNumber(maxVal * ratio);
    }

    const n = categories.length;
    const stepX = plotW / Math.max(1, n);

    // X axis labels (skip labels if crowded)
    const maxLabels = Math.max(4, Math.floor(plotW / 72));
    const skip = Math.max(1, Math.ceil(n / maxLabels));
    categories.forEach((cat, idx) => {
      if (idx % skip !== 0 && idx !== n - 1) return;
      const cx = padLeft + idx * stepX + stepX / 2;
      const lbl = el(
        "text",
        {
          x: cx,
          y: padTop + plotH + 18,
          fill: highlightX === cat ? "#22d3ee" : textColor,
          "font-size": 10.5,
          "text-anchor": "middle",
          "font-weight": highlightX === cat ? 700 : 400,
        },
        svg
      );
      lbl.textContent = truncateLabel(cat, n > 10 ? 10 : 15);
    });

    if (type === "bar") {
      const groupW = Math.min(54, stepX * 0.72);
      const barW = Math.max(6, groupW / y.length - 2);

      rows.forEach((row, idx) => {
        const cat = String(row[x] ?? "");
        const baseX = padLeft + idx * stepX + (stepX - groupW) / 2;

        y.forEach((col, sIdx) => {
          const val = Math.max(0, Number(row[col]) || 0);
          const barH = (val / maxVal) * plotH;
          const bx = baseX + sIdx * (barW + 2);
          const by = padTop + plotH - barH;
          const color = PALETTE[sIdx % PALETTE.length];
          const isDimmed = highlightX && highlightX !== cat;

          const rectEl = el(
            "rect",
            {
              x: bx,
              y: by,
              width: barW,
              height: Math.max(2, barH),
              rx: 4,
              fill: color,
              opacity: isDimmed ? 0.35 : 0.92,
              style: "cursor:pointer; transition: opacity 0.15s;",
            },
            svg
          );

          rectEl.addEventListener("mousemove", (evt) => {
            rectEl.setAttribute("opacity", "1");
            showTooltip(
              evt,
              `<strong>${cat}</strong><br/>${col}: <b>${formatNumber(val)}</b>`
            );
          });
          rectEl.addEventListener("mouseleave", () => {
            rectEl.setAttribute("opacity", isDimmed ? "0.35" : "0.92");
            hideTooltip();
          });
          if (onSelect) {
            rectEl.addEventListener("click", () => onSelect(cat, row));
          }
        });
      });
    } else {
      // Line or Area
      const defs = el("defs", {}, svg);
      y.forEach((col, sIdx) => {
        const color = PALETTE[sIdx % PALETTE.length];
        const pts = rows.map((row, idx) => {
          const val = Math.max(0, Number(row[col]) || 0);
          const px = padLeft + idx * stepX + stepX / 2;
          const py = padTop + plotH - (val / maxVal) * plotH;
          return { px, py, val, cat: String(row[x] ?? ""), row };
        });

        if (!pts.length) return;
        const lineD = pts.map((p, i) => `${i === 0 ? "M" : "L"}${p.px.toFixed(1)},${p.py.toFixed(1)}`).join(" ");

        if (type === "area") {
          const gradId = `grad-${Math.random().toString(36).slice(2, 8)}`;
          const grad = el("linearGradient", { id: gradId, x1: "0", y1: "0", x2: "0", y2: "1" }, defs);
          el("stop", { offset: "0%", "stop-color": color, "stop-opacity": "0.38" }, grad);
          el("stop", { offset: "100%", "stop-color": color, "stop-opacity": "0.02" }, grad);

          const areaD = `${lineD} L${pts[pts.length - 1].px.toFixed(1)},${(padTop + plotH).toFixed(1)} L${pts[0].px.toFixed(1)},${(padTop + plotH).toFixed(1)} Z`;
          el("path", { d: areaD, fill: `url(#${gradId})` }, svg);
        }

        el("path", { d: lineD, fill: "none", stroke: color, "stroke-width": 2.6, "stroke-linecap": "round", "stroke-linejoin": "round" }, svg);

        pts.forEach((p) => {
          const dot = el(
            "circle",
            { cx: p.px, cy: p.py, r: 4.5, fill: color, stroke: "#0b1020", "stroke-width": 1.5, style: "cursor:pointer;" },
            svg
          );
          dot.addEventListener("mousemove", (evt) => {
            dot.setAttribute("r", "6.5");
            showTooltip(evt, `<strong>${p.cat}</strong><br/>${col}: <b>${formatNumber(p.val)}</b>`);
          });
          dot.addEventListener("mouseleave", () => {
            dot.setAttribute("r", "4.5");
            hideTooltip();
          });
          if (onSelect) {
            dot.addEventListener("click", () => onSelect(p.cat, p.row));
          }
        });
      });
    }
  }

  function renderPie(svg, width, height, rows, xCol, yCol, textColor, onSelect, highlightX) {
    const items = rows
      .map((r) => ({ label: String(r[xCol] ?? ""), val: Math.max(0, Number(r[yCol]) || 0), row: r }))
      .filter((d) => d.val > 0);
    const total = items.reduce((a, b) => a + b.val, 0);
    if (!total) return;

    const legendW = Math.min(180, width * 0.4);
    const cx = (width - legendW) / 2;
    const cy = height / 2;
    const outerR = Math.max(45, Math.min(cx - 16, cy - 16));
    const innerR = outerR * 0.54;

    let angle = -Math.PI / 2;
    items.slice(0, 8).forEach((item, idx) => {
      const slice = (item.val / total) * Math.PI * 2;
      const endAngle = angle + slice;
      const largeArc = slice > Math.PI ? 1 : 0;

      const x1 = cx + outerR * Math.cos(angle);
      const y1 = cy + outerR * Math.sin(angle);
      const x2 = cx + outerR * Math.cos(endAngle);
      const y2 = cy + outerR * Math.sin(endAngle);
      const ix1 = cx + innerR * Math.cos(endAngle);
      const iy1 = cy + innerR * Math.sin(endAngle);
      const ix2 = cx + innerR * Math.cos(angle);
      const iy2 = cy + innerR * Math.sin(angle);

      const d = [
        `M ${x1} ${y1}`,
        `A ${outerR} ${outerR} 0 ${largeArc} 1 ${x2} ${y2}`,
        `L ${ix1} ${iy1}`,
        `A ${innerR} ${innerR} 0 ${largeArc} 0 ${ix2} ${iy2}`,
        "Z",
      ].join(" ");

      const color = PALETTE[idx % PALETTE.length];
      const dimmed = highlightX && highlightX !== item.label;
      const path = el(
        "path",
        { d, fill: color, opacity: dimmed ? 0.35 : 0.92, style: "cursor:pointer; transition:opacity 0.15s;" },
        svg
      );

      const pct = ((item.val / total) * 100).toFixed(1);
      path.addEventListener("mousemove", (evt) => {
        path.setAttribute("opacity", "1");
        showTooltip(evt, `<strong>${item.label}</strong><br/>${yCol}: <b>${formatNumber(item.val)}</b> (${pct}%)`);
      });
      path.addEventListener("mouseleave", () => {
        path.setAttribute("opacity", dimmed ? "0.35" : "0.92");
        hideTooltip();
      });
      if (onSelect) {
        path.addEventListener("click", () => onSelect(item.label, item.row));
      }

      // Legend item
      const ly = 24 + idx * 24;
      const lx = width - legendW + 8;
      if (ly < height - 12) {
        el("rect", { x: lx, y: ly - 9, width: 10, height: 10, rx: 3, fill: color }, svg);
        const t = el("text", { x: lx + 16, y: ly, fill: textColor, "font-size": 11.5 }, svg);
        t.textContent = `${truncateLabel(item.label, 14)} (${pct}%)`;
      }

      angle = endAngle;
    });

    const centerText = el("text", { x: cx, y: cy + 4, fill: textColor, "font-size": 12, "font-weight": 700, "text-anchor": "middle" }, svg);
    centerText.textContent = formatNumber(total);
  }

  function renderScatter(svg, rows, xCol, yCol, padLeft, padTop, plotW, plotH, textColor, gridColor) {
    const pts = rows.map((r, i) => ({
      xVal: typeof r[xCol] === "number" ? r[xCol] : i + 1,
      yVal: Number(r[yCol]) || 0,
      label: String(r[xCol] ?? i),
    }));
    const maxX = Math.max(...pts.map((p) => p.xVal), 1) * 1.1;
    const maxY = Math.max(...pts.map((p) => p.yVal), 1) * 1.1;

    el("line", { x1: padLeft, y1: padTop + plotH, x2: padLeft + plotW, y2: padTop + plotH, stroke: gridColor }, svg);
    el("line", { x1: padLeft, y1: padTop, x2: padLeft, y2: padTop + plotH, stroke: gridColor }, svg);

    pts.forEach((p, idx) => {
      const px = padLeft + (p.xVal / maxX) * plotW;
      const py = padTop + plotH - (p.yVal / maxY) * plotH;
      const dot = el("circle", { cx: px, cy: py, r: 5.5, fill: PALETTE[idx % PALETTE.length], opacity: 0.88, style: "cursor:pointer;" }, svg);
      dot.addEventListener("mousemove", (evt) => {
        showTooltip(evt, `<strong>${p.label}</strong><br/>${yCol}: <b>${formatNumber(p.yVal)}</b>`);
      });
      dot.addEventListener("mouseleave", hideTooltip);
    });

    const lbl = el("text", { x: padLeft + plotW / 2, y: padTop + plotH + 22, fill: textColor, "font-size": 11, "text-anchor": "middle" }, svg);
    lbl.textContent = xCol;
  }

  window.InteractiveCharts = { renderChart, formatNumber };
})();
