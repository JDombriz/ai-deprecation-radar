(function () {
  "use strict";

  function positionTooltip(tooltip, ev) {
    const pad = 12;
    const vw = window.innerWidth || document.documentElement.clientWidth || 1280;
    const vh = window.innerHeight || document.documentElement.clientHeight || 800;
    const tw = tooltip.offsetWidth || 220;
    const th = tooltip.offsetHeight || 84;
    tooltip.style.left = Math.min(Math.max(pad, ev.clientX + 12), Math.max(pad, vw - tw - pad)) + "px";
    tooltip.style.top = Math.min(Math.max(pad, ev.clientY + 12), Math.max(pad, vh - th - pad)) + "px";
  }

  function renderTimelineChart(models, deps) {
    const { t, fmtNum, escapeHtml } = deps;
    const wrap = document.getElementById("timeline-chart-wrap");
    if (!wrap) return;

    const upcoming = models.filter((m) => m.days_remaining >= 0 && m.days_remaining <= 365);
    if (!upcoming.length) {
      wrap.innerHTML = `<p class="section-desc">${escapeHtml(t("empty_table_msg"))}</p>`;
      return;
    }

    // Build next 12 YYYY-MM buckets from today
    const now = new Date();
    const buckets = [];
    const bucketMap = new Map();
    for (let i = 0; i < 12; i++) {
      const d = new Date(Date.UTC(now.getUTCFullYear(), now.getUTCMonth() + i, 1));
      const ym = `${d.getUTCFullYear()}-${String(d.getUTCMonth() + 1).padStart(2, "0")}`;
      const b = { ym, label: ym.slice(2), critical: 0, soon: 0, planned: 0, total: 0 };
      buckets.push(b);
      bucketMap.set(ym, b);
    }

    for (const m of upcoming) {
      const ym = String(m.shutdown_date || "").slice(0, 7);
      const b = bucketMap.get(ym);
      if (!b) continue;
      b[m.urgency] = (b[m.urgency] || 0) + 1;
      b.total += 1;
    }

    const maxTotal = Math.max(...buckets.map((b) => b.total), 1);
    const W = 640;
    const H = 260;
    const pad = { top: 24, right: 16, bottom: 36, left: 36 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;
    const step = plotW / buckets.length;
    const barW = step * 0.62;

    const bars = buckets
      .map((b, i) => {
        const x = pad.left + i * step + (step - barW) / 2;
        const segments = [
          { key: "critical", val: b.critical, color: "var(--red)" },
          { key: "soon", val: b.soon, color: "var(--amber)" },
          { key: "planned", val: b.planned, color: "var(--baseline-accent)" },
        ];
        let curY = pad.top + plotH;
        const rects = segments
          .map((seg) => {
            if (!seg.val) return "";
            const h = (seg.val / maxTotal) * plotH;
            curY -= h;
            return `<rect x="${x.toFixed(1)}" y="${curY.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${seg.color}" fill-opacity="0.92" />`;
          })
          .join("");

        const countLabel = b.total
          ? `<text x="${(x + barW / 2).toFixed(1)}" y="${(curY - 5).toFixed(1)}" fill="var(--text)" font-size="10" font-weight="600" text-anchor="middle">${fmtNum(b.total, 0)}</text>`
          : "";

        return `
          <g class="timeline-bar" data-ym="${escapeHtml(b.ym)}" data-total="${b.total}" data-crit="${b.critical}" data-soon="${b.soon}" data-plan="${b.planned}">
            ${rects}
            ${countLabel}
            <text x="${(x + barW / 2).toFixed(1)}" y="${H - 12}" fill="var(--text-muted)" font-size="10" text-anchor="middle">${escapeHtml(b.label)}</text>
          </g>
        `;
      })
      .join("");

    wrap.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Upcoming retirements timeline">
        <line x1="${pad.left}" y1="${pad.top + plotH}" x2="${W - pad.right}" y2="${pad.top + plotH}" stroke="var(--border)" />
        ${bars}
      </svg>
    `;

    const tooltip = document.getElementById("chart-tooltip");
    if (!tooltip) return;
    wrap.querySelectorAll(".timeline-bar").forEach((el) => {
      el.addEventListener("mouseenter", (ev) => {
        const ym = el.getAttribute("data-ym");
        const total = el.getAttribute("data-total");
        const crit = el.getAttribute("data-crit");
        const soon = el.getAttribute("data-soon");
        const plan = el.getAttribute("data-plan");
        tooltip.innerHTML = `
          <strong>${escapeHtml(ym)}</strong> (${escapeHtml(total)})<br>
          ${escapeHtml(t("urg_critical"))}: ${escapeHtml(crit)}<br>
          ${escapeHtml(t("urg_soon"))}: ${escapeHtml(soon)}<br>
          ${escapeHtml(t("urg_planned"))}: ${escapeHtml(plan)}
        `;
        tooltip.hidden = false;
        positionTooltip(tooltip, ev);
      });
      el.addEventListener("mousemove", (ev) => positionTooltip(tooltip, ev));
      el.addEventListener("mouseleave", () => {
        tooltip.hidden = true;
      });
    });
  }

  function renderPlatformChart(models, deps) {
    const { t, fmtNum, escapeHtml } = deps;
    const wrap = document.getElementById("platform-chart-wrap");
    if (!wrap) return;

    const counts = new Map();
    for (const m of models) {
      const p = m.platform || "Other";
      if (!counts.has(p)) counts.set(p, { platform: p, upcoming: 0, retired: 0, total: 0 });
      const entry = counts.get(p);
      if (m.days_remaining < 0) entry.retired += 1;
      else entry.upcoming += 1;
      entry.total += 1;
    }

    const rows = Array.from(counts.values())
      .sort((a, b) => b.total - a.total)
      .slice(0, 7);

    if (!rows.length) {
      wrap.innerHTML = `<p class="section-desc">${escapeHtml(t("empty_table_msg"))}</p>`;
      return;
    }

    const maxVal = Math.max(...rows.map((r) => r.total), 1);
    const W = 440;
    const H = 260;
    const pad = { top: 28, right: 42, bottom: 16, left: 108 };
    const plotW = W - pad.left - pad.right;
    const plotH = H - pad.top - pad.bottom;
    const rowH = plotH / rows.length;
    const barH = Math.min(20, rowH * 0.56);

    const bars = rows
      .map((r, i) => {
        const y = pad.top + i * rowH + (rowH - barH) / 2;
        const upW = (r.upcoming / maxVal) * plotW;
        const retW = (r.retired / maxVal) * plotW;
        return `
          <text x="${pad.left - 8}" y="${(y + barH / 2).toFixed(1)}" fill="var(--text)" font-size="11" text-anchor="end" dominant-baseline="middle">${escapeHtml(r.platform)}</text>
          <rect x="${pad.left}" y="${y.toFixed(1)}" width="${upW.toFixed(1)}" height="${barH.toFixed(1)}" rx="4" fill="var(--accent)" fill-opacity="0.9" />
          <rect x="${(pad.left + upW).toFixed(1)}" y="${y.toFixed(1)}" width="${retW.toFixed(1)}" height="${barH.toFixed(1)}" rx="4" fill="var(--text-muted)" fill-opacity="0.4" />
          <text x="${(pad.left + upW + retW + 6).toFixed(1)}" y="${(y + barH / 2).toFixed(1)}" fill="var(--text-muted)" font-size="10.5" dominant-baseline="middle">${fmtNum(r.total, 0)}</text>
        `;
      })
      .join("");

    wrap.innerHTML = `
      <div class="chart-legend" aria-hidden="true">
        <span class="chart-legend-item"><span class="legend-dot" style="background:var(--accent)"></span>${escapeHtml(t("chart_upcoming"))}</span>
        <span class="chart-legend-item"><span class="legend-dot" style="background:var(--text-muted);opacity:0.5"></span>${escapeHtml(t("chart_retired"))}</span>
      </div>
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Tracked entries by platform">
        ${bars}
      </svg>
    `;
  }

  window.ADR_CHARTS = { renderTimelineChart, renderPlatformChart };
})();
