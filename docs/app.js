(function () {
  "use strict";

  const I18N = window.ADR_I18N || { en: {}, es: {} };
  const CHECKER = window.ADR_CHECKER || {};
  const CHARTS = window.ADR_CHARTS || {};

  function safeStorageGet(key) {
    try {
      return localStorage.getItem(key);
    } catch (_) {
      return null;
    }
  }

  function safeStorageSet(key, val) {
    try {
      localStorage.setItem(key, val);
    } catch (_) {}
  }

  function safeStorageRemove(key) {
    try {
      localStorage.removeItem(key);
    } catch (_) {}
  }

  const WATCHLIST_KEY = "adr-watchlist-v1";
  const NOTES_KEY = "adr-notes-v1";
  function loadJsonSet(k) { try { const a = JSON.parse(safeStorageGet(k) || "[]"); return new Set(Array.isArray(a) ? a : []); } catch (_) { return new Set(); } }
  function loadJsonMap(k) { try { const o = JSON.parse(safeStorageGet(k) || "{}"); return o && typeof o === "object" && !Array.isArray(o) ? o : {}; } catch (_) { return {}; } }

  const state = {
    latest: null,
    changelog: [],
    history: [],
    lang: "en",
    search: "",
    platform: "",
    provider: "",
    urgency: "all",
    multiCloudOnly: false,
    sortKey: "days_remaining",
    sortDir: "asc",
    lastScanResult: null,
    modalModel: null,
    crossPricing: null,
    onlyWatchlist: false,
    filtersOpen: false,
    watchlist: loadJsonSet(WATCHLIST_KEY),
    notes: loadJsonMap(NOTES_KEY),
    lastSortedRows: [],
  };

  let lastFocusedBeforeModal = null;
  let lastFocusedBeforeBriefing = null;

  function t(key, vars = {}) {
    const dict = I18N[state.lang] || I18N.en;
    let str = dict[key] ?? I18N.en[key] ?? key;
    for (const [k, v] of Object.entries(vars)) {
      str = str.replaceAll(`{${k}}`, String(v));
    }
    return str;
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function getLocale() {
    return state.lang === "es" ? "es-ES" : "en-US";
  }

  function fmtNum(val, minDec = 0, maxDec = minDec) {
    return Number(val).toLocaleString(getLocale(), {
      minimumFractionDigits: minDec,
      maximumFractionDigits: maxDec,
      useGrouping: "always",
    });
  }

  function fmtCtx(tokens) {
    if (!tokens) return "—";
    if (tokens >= 1_000_000) return fmtNum(tokens / 1_000_000, 0, 1) + "M";
    if (tokens >= 1_000) return fmtNum(Math.round(tokens / 1_000), 0, 0) + "K";
    return fmtNum(tokens, 0, 0);
  }

  function urgencyBadge(urgency) {
    const cls =
      urgency === "critical" ? "badge-red" :
      urgency === "soon" ? "badge-amber" :
      urgency === "planned" ? "badge-accent" : "badge-muted";
    const label = t("filter_" + (urgency || "planned"));
    return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
  }

  function formatCountdown(days) {
    if (days === 0) return t("days_today");
    if (days > 0) return t("days_left", { n: fmtNum(days, 0) });
    return t("days_ago", { n: fmtNum(Math.abs(days), 0) });
  }

  function buildIcsContent(models, filenameTitle) {
    const lines = [
      "BEGIN:VCALENDAR",
      "VERSION:2.0",
      "PRODID:-//JDombriz//AI Deprecation Radar//EN",
      "CALSCALE:GREGORIAN",
    ];
    for (const m of models) {
      if (!m.shutdown_date) continue;
      const dt = m.shutdown_date.replaceAll("-", "");
      const uid = `${m.uid.replace(/[^a-zA-Z0-9.-]/g, "_")}@ai-deprecation-radar`;
      const summary = `[AI Deprecation] ${m.provider} (${m.platform}): ${m.id} shutdown`;
      const desc = `Recommended replacement: ${m.replacement_model || "Check docs"}. Docs: ${m.official_docs_url || ""}`;
      lines.push(
        "BEGIN:VEVENT",
        `UID:${uid}`,
        `DTSTART;VALUE=DATE:${dt}`,
        `DTEND;VALUE=DATE:${dt}`,
        `SUMMARY:${summary}`,
        `DESCRIPTION:${desc}`,
        "END:VEVENT"
      );
    }
    lines.push("END:VCALENDAR");
    return { content: lines.join("\r\n") + "\r\n", filename: filenameTitle };
  }

  function downloadIcs(models, filename = "ai-deprecations.ics") {
    if (!models.length) return;
    const { content } = buildIcsContent(models, filename);
    const blob = new Blob([content], { type: "text/calendar;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function applyStaticI18n() {
    document.documentElement.lang = state.lang;
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = t(el.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach((el) => {
      el.setAttribute("placeholder", t(el.dataset.i18nPlaceholder));
    });
    const theme = document.documentElement.getAttribute("data-theme") || "dark";
    const themeBtn = document.getElementById("theme-toggle");
    const themeLabel = theme === "dark" ? t("light_mode") : t("dark_mode");
    themeBtn.textContent = theme === "dark" ? "☀" : "☾";
    themeBtn.setAttribute("aria-label", themeLabel);
    themeBtn.setAttribute("title", themeLabel);
    document.getElementById("lang-en").classList.toggle("active", state.lang === "en");
    document.getElementById("lang-es").classList.toggle("active", state.lang === "es");
    document.getElementById("platform-product-optgroup")?.setAttribute("label", t("non_api_optgroup"));
  }

  function initTheme() {
    const saved = safeStorageGet("ai-radar-suite-theme") || safeStorageGet("adr-theme") || "dark";
    document.documentElement.setAttribute("data-theme", saved);
    const btn = document.getElementById("theme-toggle");
    btn.addEventListener("click", () => {
      const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      safeStorageSet("ai-radar-suite-theme", next);
      safeStorageSet("adr-theme", next);
      const label = next === "dark" ? t("light_mode") : t("dark_mode");
      btn.textContent = next === "dark" ? "☀" : "☾";
      btn.setAttribute("aria-label", label);
      btn.setAttribute("title", label);
    });
  }

  function initLang() {
    state.lang = safeStorageGet("ai-radar-suite-lang") || safeStorageGet("adr-lang") || "en";
    applyStaticI18n();
    document.querySelectorAll(".lang-seg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const nextLang = btn.dataset.lang;
        if (!nextLang || nextLang === state.lang) return;
        state.lang = nextLang;
        safeStorageSet("ai-radar-suite-lang", state.lang);
        safeStorageSet("adr-lang", state.lang);
        applyStaticI18n();
        if (state.latest) {
          renderKPIs();
          renderMultiCloud();
          renderChangelog();
          renderCharts();
          updateWatchlistBtn();
          updateFiltersToggleBtn();
          renderTable();
          if (state.lastScanResult) renderCheckerResults(state.lastScanResult);
        }
      });
    });
  }

  async function loadData() {
    if (window.__AI_DEPRECATION_BOOTSTRAP__) {
      const b = window.__AI_DEPRECATION_BOOTSTRAP__;
      state.latest = b.latest;
      state.changelog = b.changelog || [];
      state.history = b.history || [];
      return;
    }
    const [latest, changelog, history] = await Promise.all([
      fetch("./data/latest.json").then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status} loading latest.json`);
        return r.json();
      }),
      fetch("./data/changelog.json").then((r) => (r.ok ? r.json() : [])).catch(() => []),
      fetch("./data/history.json").then((r) => (r.ok ? r.json() : [])).catch(() => []),
    ]);
    state.latest = latest;
    state.changelog = changelog;
    state.history = history;
  }

  function renderKPIs() {
    const s = state.latest.summary;
    const uc = s.urgency_counts || {};
    const statusText = document.querySelector("#last-updated-badge .status-text");
    if (statusText) statusText.textContent = `${t("updated")} ${s.date}`;

    document.getElementById("kpi-critical").textContent = fmtNum(uc.critical || 0, 0);
    document.getElementById("kpi-soon").textContent = fmtNum(uc.soon || 0, 0);
    document.getElementById("kpi-planned").textContent = fmtNum(uc.planned || 0, 0);
    document.getElementById("kpi-retired").textContent = fmtNum(uc.retired || 0, 0);
    document.getElementById("kpi-multicloud").textContent = fmtNum(s.multi_cloud_families_count || 0, 0);

    document.querySelectorAll(".kpi-filter-btn").forEach((btn) => {
      const targetUrg = btn.dataset.urgency;
      const isMc = btn.dataset.multicloud === "1";
      const active = isMc ? state.multiCloudOnly : (!state.multiCloudOnly && state.urgency === targetUrg);
      btn.classList.toggle("active", Boolean(active));
    });
  }

  function getAllRecords() {
    return [...(state.latest?.models || []), ...(state.latest?.product_notices || [])];
  }

  function getProductPlatformSet() {
    return new Set((state.latest?.product_notices || []).map((m) => m.platform));
  }

  function populateDropdowns() {
    const models = state.latest.models || [];
    const productNotices = state.latest.product_notices || [];
    const platforms = Array.from(new Set(models.map((m) => m.platform))).sort();
    const productPlatforms = Array.from(new Set(productNotices.map((m) => m.platform))).sort();
    const providers = Array.from(new Set(getAllRecords().map((m) => m.provider))).sort();

    const platSel = document.getElementById("platform-filter");
    for (const p of platforms) {
      const opt = document.createElement("option");
      opt.value = p;
      opt.textContent = p;
      platSel.appendChild(opt);
    }
    if (productPlatforms.length) {
      const grp = document.createElement("optgroup");
      grp.id = "platform-product-optgroup";
      grp.label = t("non_api_optgroup");
      for (const p of productPlatforms) {
        const opt = document.createElement("option");
        opt.value = p;
        opt.textContent = p;
        grp.appendChild(opt);
      }
      platSel.appendChild(grp);
    }

    const provSel = document.getElementById("provider-filter");
    for (const p of providers) {
      const opt = document.createElement("option");
      opt.value = p;
      opt.textContent = p;
      provSel.appendChild(opt);
    }
  }

  function updateWatchlistBtn() {
    const btn = document.getElementById("btn-watchlist-filter");
    if (!btn) return;
    btn.classList.toggle("btn-watch-active", state.onlyWatchlist);
    btn.textContent = `★ ${t("btn_watchlist")} (${state.watchlist.size})`;
  }
  function updateFiltersToggleBtn() {
    const btn = document.getElementById("btn-toggle-filters");
    const panel = document.getElementById("filters-secondary");
    if (!btn || !panel) return;
    const cnt = (state.platform ? 1 : 0) + (state.provider ? 1 : 0) + (state.multiCloudOnly ? 1 : 0);
    panel.classList.toggle("open", state.filtersOpen);
    btn.setAttribute("aria-expanded", String(state.filtersOpen));
    btn.textContent = `${t("btn_filters")}${cnt > 0 ? ` (${cnt})` : ""} ${state.filtersOpen ? "▴" : "▾"}`;
  }
  function syncDrawerStarBtn() {
    const btn = document.getElementById("drawer-star-btn");
    if (!btn || !state.modalModel) return;
    const on = state.watchlist.has(state.modalModel.uid);
    btn.classList.toggle("btn-watch-active", on);
    btn.textContent = on ? t("watch_saved") : t("watch_add");
  }
  function toggleWatchlist(uid) {
    if (!uid) return;
    if (state.watchlist.has(uid)) state.watchlist.delete(uid);
    else state.watchlist.add(uid);
    if (state.watchlist.size === 0) state.onlyWatchlist = false;
    safeStorageSet(WATCHLIST_KEY, JSON.stringify(Array.from(state.watchlist)));
    updateWatchlistBtn();
    syncDrawerStarBtn();
    renderTable();
  }
  async function copyTextResilient(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      try { await Promise.race([navigator.clipboard.writeText(text), new Promise((_, rej) => setTimeout(() => rej(new Error("timeout")), 1200))]); return true; } catch (_) {}
    }
    try { const ta = document.createElement("textarea"); ta.value = text; ta.setAttribute("readonly", ""); ta.style.cssText = "position:fixed;top:-9999px;opacity:0;"; document.body.appendChild(ta); ta.focus(); ta.select(); const ok = document.execCommand("copy"); ta.remove(); return Boolean(ok); } catch (_) { return false; }
  }
  function buildMigrationPlanMarkdown() {
    const list = getAllRecords().filter((m) => state.watchlist.has(m.uid) || Boolean((state.notes[m.uid] || "").trim()));
    const dateStr = state.latest?.summary?.date || new Date().toISOString().slice(0, 10);
    if (!list.length) return `# AI Deprecation Radar — Migration Plan (${dateStr})\n\nNo watched models or notes yet.\n`;
    const lines = [`# AI Deprecation Radar — Migration Plan (${dateStr})`, "", `- Tracked models: **${list.length}**`, ""];
    for (const m of list) {
      const note = (state.notes[m.uid] || "").trim();
      lines.push(`- [ ] **${m.id}** (${m.platform} · ${m.urgency}) — Shutdown: ${m.shutdown_date} (${formatCountdown(m.days_remaining)})`);
      lines.push(`  - Replacement: \`${m.replacement_model || "Check docs"}\``);
      if (note) lines.push(`  - Migration Note: ${note}`);
    }
    return lines.join("\n") + "\n";
  }
  function stepDrawer(delta) {
    if (!state.modalModel || !state.lastSortedRows.length) return;
    const idx = state.lastSortedRows.findIndex((m) => m.uid === state.modalModel.uid);
    const nextIdx = idx + delta;
    if (idx >= 0 && nextIdx >= 0 && nextIdx < state.lastSortedRows.length) openModal(state.lastSortedRows[nextIdx]);
  }
  function getFilteredModels() {
    const q = state.search.trim().toLowerCase();
    const isProductFilter = Boolean(state.platform && getProductPlatformSet().has(state.platform));
    const pool = isProductFilter ? (state.latest.product_notices || []) : (state.latest.models || []);
    return pool.filter((m) => {
      if (state.onlyWatchlist && !state.watchlist.has(m.uid)) return false;
      if (q) {
        const hay = `${m.id} ${m.name} ${m.canonical_family} ${m.provider} ${m.platform} ${m.replacement_model}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      if (state.platform && m.platform !== state.platform) return false;
      if (state.provider && m.provider !== state.provider) return false;
      if (state.urgency !== "all" && m.urgency !== state.urgency) return false;
      if (state.multiCloudOnly && !m.multi_cloud) return false;
      return true;
    });
  }


  function normPriceKey(rawId) {
    return String(rawId || "")
      .trim()
      .toLowerCase()
      .replace(/:(free|beta|extended|thinking|batch)$/, "")
      .replace(/^(openai|anthropic|google|gemini|meta-llama|meta|mistralai|mistral|deepseek|qwen|cohere|x-ai|amazon|bedrock\/anthropic\.|bedrock\/|azure_ai\/|azure\/|vertex_ai\/|openrouter\/)\/?/, "")
      .replace(/@default$/, "")
      .replace(/[^a-z0-9._-]+/g, "-")
      .replace(/^-+|-+$/g, "");
  }

  function lookupPriceModel(rawText) {
    if (!state.crossPricing || !rawText) return null;
    const raw = String(rawText).trim();
    if (/^check provider/i.test(raw)) return null;
    const direct = state.crossPricing.get(raw.toLowerCase());
    if (direct) return direct;
    const norm = state.crossPricing.get(normPriceKey(raw));
    if (norm) return norm;
    const tokens = raw.match(/[a-zA-Z0-9][a-zA-Z0-9._/-]{3,}/g) || [];
    for (const tok of tokens) {
      const m = state.crossPricing.get(tok.toLowerCase()) || state.crossPricing.get(normPriceKey(tok));
      if (m) return m;
    }
    return null;
  }

  function getMigrationCostDelta(model) {
    if (!state.crossPricing || !model) return null;
    const replModel = lookupPriceModel(model.replacement_model);
    if (!replModel) return null;
    const oldModel = lookupPriceModel(model.id) || lookupPriceModel(model.canonical_family);
    const newPrice = Number(replModel.blended_per_1m || 0);
    const newFmt = "$" + newPrice.toFixed(2) + "/1M";
    if (oldModel && Number(oldModel.blended_per_1m || 0) > 0 && newPrice >= 0) {
      const oldPrice = Number(oldModel.blended_per_1m);
      const pct = Math.round(((newPrice - oldPrice) / oldPrice) * 100);
      const sign = pct > 0 ? "+" : "";
      return {
        oldModel,
        newModel: replModel,
        oldPrice,
        newPrice,
        pctDelta: pct,
        label: (pct !== 0 ? `${sign}${pct}% · ` : "~0% · ") + newFmt,
      };
    }
    return { oldModel: null, newModel: replModel, oldPrice: null, newPrice, pctDelta: null, label: newFmt };
  }

  async function loadCrossPricingData() {
    if (!/^https?:$/.test(window.location.protocol)) return;
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 5000);
    try {
      const resp = await fetch("/llm-pricing-radar/data/latest.json", { signal: ctrl.signal });
      if (!resp.ok) return;
      const pricing = await resp.json();
      if (!pricing || !Array.isArray(pricing.models)) return;
      const map = new Map();
      for (const pm of pricing.models) {
        const k1 = String(pm.id || "").toLowerCase();
        const k2 = normPriceKey(pm.id);
        if (k1 && !map.has(k1)) map.set(k1, pm);
        if (k2 && !map.has(k2)) map.set(k2, pm);
      }
      state.crossPricing = map;
      renderTable();
      if (state.lastScanResult) renderCheckerResults(state.lastScanResult);
    } catch (_e) {
      // silent fallback
    } finally {
      clearTimeout(timer);
    }
  }

  function renderTable() {
    const tbody = document.getElementById("models-tbody");
    const rows = getFilteredModels();

    rows.sort((a, b) => {
      const key = state.sortKey;
      const dir = state.sortDir === "asc" ? 1 : -1;
      if (key === "days_remaining") {
        const aRet = a.days_remaining < 0 ? 1 : 0;
        const bRet = b.days_remaining < 0 ? 1 : 0;
        if (aRet !== bRet && state.sortDir === "asc") return aRet - bRet;
      }
      const va = a[key];
      const vb = b[key];
      if (va === null || va === undefined) return 1;
      if (vb === null || vb === undefined) return -1;
      if (typeof va === "string") return va.localeCompare(vb) * dir;
      if (va !== vb) return (va - vb) * dir;
      return a.id.localeCompare(b.id);
    });

    state.lastSortedRows = rows;
    document.getElementById("results-count").textContent = t("models_count", { n: fmtNum(rows.length, 0) });
    updateWatchlistBtn();
    updateFiltersToggleBtn();

    const hasFilters = Boolean(
      state.onlyWatchlist || state.search.trim() || state.platform || state.provider || state.urgency !== "all" || state.multiCloudOnly
    );
    const clearBtn = document.getElementById("clear-filters-btn");
    if (clearBtn) clearBtn.hidden = !hasFilters;

    if (!rows.length) {
      tbody.innerHTML = `
        <tr class="empty-row">
          <td colspan="8" class="empty-state-cell">
            <p>${escapeHtml(t("empty_table_msg"))}</p>
            <button type="button" class="btn btn-secondary btn-sm empty-clear-btn">${escapeHtml(t("clear_filters"))}</button>
          </td>
        </tr>
      `;
      return;
    }

    tbody.innerHTML = rows
      .slice(0, 400)
      .map((m) => {
        const mcTag = m.multi_cloud ? `<span class="badge badge-accent mc-tag" title="Multi-cloud">☁</span>` : "";
        return `
          <tr data-uid="${escapeHtml(m.uid)}" tabindex="0">
            <td class="model-name-cell" title="${escapeHtml(m.id)}"><button type="button" class="row-star-btn${state.watchlist.has(m.uid) ? " is-starred" : ""}" data-star-uid="${escapeHtml(m.uid)}" aria-label="Toggle watchlist">${state.watchlist.has(m.uid) ? "★" : "☆"}</button>${escapeHtml(m.id)}${mcTag}${(state.notes[m.uid] || "").trim() ? '<span class="row-note-dot" title="Has migration note">✎</span>' : ""}</td>
            <td>${escapeHtml(m.provider)}</td>
            <td><span class="badge badge-muted">${escapeHtml(m.platform)}</span></td>
            <td>${urgencyBadge(m.urgency)}</td>
            <td class="mono">${escapeHtml(m.shutdown_date)}</td>
            <td class="num">${escapeHtml(formatCountdown(m.days_remaining))}</td>
            <td class="truncate" title="${escapeHtml(m.replacement_model)}"><code>${escapeHtml(m.replacement_model)}</code>${(() => { const d = getMigrationCostDelta(m); if (!d) return ""; const cls = d.pctDelta !== null ? (d.pctDelta < 0 ? "cross-pill-save" : (d.pctDelta > 0 ? "cross-pill-up" : "cross-pill-muted")) : "cross-pill-muted"; return `<span class="cross-pill ${cls}" title="via LLM Pricing Radar">${escapeHtml(d.label)}</span>`; })()}</td>
            <td class="actions-cell">
              <button type="button" class="btn btn-ghost btn-xs row-ics-btn" data-uid="${escapeHtml(m.uid)}" title=".ics">${escapeHtml(t("btn_ics"))}</button>
            </td>
          </tr>
        `;
      })
      .join("");
  }

  function renderMultiCloud() {
    const groups = state.latest.multi_cloud_groups || [];
    const badge = document.getElementById("mc-count-badge");
    if (badge) badge.textContent = t("mc_count", { n: fmtNum(groups.length, 0) });

    const grid = document.getElementById("mc-grid");
    if (!grid) return;

    const upcomingGroups = groups.filter((g) => g.max_days_remaining >= 0).slice(0, 9);
    const listToShow = upcomingGroups.length ? upcomingGroups : groups.slice(0, 9);

    grid.innerHTML = listToShow
      .map((g) => {
        const platRows = g.platforms
          .map(
            (p) => `
            <div class="mc-plat-row">
              <span>${escapeHtml(p.platform)}</span>
              <span class="mono">${escapeHtml(p.shutdown_date)} (${escapeHtml(formatCountdown(p.days_remaining))})</span>
            </div>
          `
          )
          .join("");

        return `
          <article class="mc-card">
            <div class="mc-card-head">
              <div>
                <span class="badge badge-muted">${escapeHtml(g.provider)}</span>
                <strong class="mono mc-fam">${escapeHtml(g.canonical_family)}</strong>
              </div>
              ${g.spread_days > 0 ? `<span class="badge badge-green">${escapeHtml(t("mc_spread", { n: fmtNum(g.spread_days, 0) }))}</span>` : ""}
            </div>
            <div class="mc-plat-list">${platRows}</div>
          </article>
        `;
      })
      .join("");
  }

  function renderChangelog() {
    const list = document.getElementById("changelog-list");
    const badge = document.getElementById("changelog-summary-badge");
    if (!state.changelog.length) {
      badge.textContent = t("changelog_none");
      list.innerHTML = `<p class="section-desc">${escapeHtml(t("changelog_empty"))}</p>`;
      return;
    }

    const latestDiff = state.changelog[0];
    const st = latestDiff.stats || {};
    if (latestDiff.is_baseline) {
      badge.textContent = t("changelog_baseline", { date: latestDiff.date });
    } else {
      const total = (st.added_count || 0) + (st.removed_count || 0) + (st.date_changes_count || 0) + (st.newly_retired_count || 0);
      badge.textContent = t("changelog_events", { n: total, date: latestDiff.date });
    }

    list.innerHTML = state.changelog
      .slice(0, 14)
      .map((entry) => {
        const items = [];
        if (entry.is_baseline) {
          items.push(`<li>${escapeHtml(t("changelog_baseline_item"))}</li>`);
        } else {
          for (const a of entry.added || []) {
            items.push(`<li><strong>${escapeHtml(t("cl_added"))}:</strong> ${escapeHtml(a.id)} (${escapeHtml(a.platform)}) — ${escapeHtml(a.shutdown_date)}</li>`);
          }
          for (const c of entry.date_changes || []) {
            const lbl = c.direction === "accelerated" ? t("cl_accelerated") : t("cl_extended");
            items.push(`<li><strong>${escapeHtml(lbl)}:</strong> ${escapeHtml(c.id)} (${escapeHtml(c.platform)}) ${escapeHtml(c.old_shutdown_date)} → ${escapeHtml(c.new_shutdown_date)}</li>`);
          }
          for (const r of entry.newly_retired || []) {
            items.push(`<li><strong>${escapeHtml(t("cl_retired"))}:</strong> ${escapeHtml(r.id)} (${escapeHtml(r.platform)})</li>`);
          }
          for (const rem of entry.removed || []) {
            items.push(`<li><strong>${escapeHtml(t("cl_removed"))}:</strong> ${escapeHtml(rem.id)} (${escapeHtml(rem.platform)})</li>`);
          }
          if (!items.length) items.push(`<li>${escapeHtml(t("changelog_no_changes"))}</li>`);
        }
        return `
          <div class="changelog-day">
            <div class="changelog-day-head">
              <strong>${escapeHtml(entry.date)}</strong>
              <span class="badge badge-muted">${entry.is_baseline ? "Baseline" : items.length}</span>
            </div>
            <ul class="changelog-items">${items.join("")}</ul>
          </div>
        `;
      })
      .join("");
  }

  function renderCharts() {
    const deps = { t, fmtNum, escapeHtml };
    if (CHARTS.renderTimelineChart) CHARTS.renderTimelineChart(state.latest.models, deps);
    if (CHARTS.renderPlatformChart) CHARTS.renderPlatformChart(state.latest.models, deps);
  }

  function renderCheckerResults(scanResult) {
    state.lastScanResult = scanResult;
    const resEl = document.getElementById("checker-results");
    const summaryEl = document.getElementById("checker-summary");
    const tbody = document.getElementById("checker-tbody");
    const actionsEl = document.getElementById("checker-export-actions");

    if (!scanResult.tokens.length) {
      resEl.hidden = false;
      summaryEl.textContent = t("checker_empty");
      tbody.innerHTML = "";
      actionsEl.hidden = true;
      return;
    }

    resEl.hidden = false;
    if (!scanResult.alerts.length) {
      summaryEl.textContent = t("checker_none_found");
      tbody.innerHTML = "";
      actionsEl.hidden = true;
      return;
    }

    const crit = scanResult.alerts.filter((a) => a.match.urgency === "critical").length;
    const soon = scanResult.alerts.filter((a) => a.match.urgency === "soon").length;
    const ret = scanResult.alerts.filter((a) => a.match.urgency === "retired").length;

    summaryEl.textContent = t("checker_summary", {
      matched: fmtNum(scanResult.alerts.length, 0),
      tokens: fmtNum(scanResult.tokens.length, 0),
      critical: fmtNum(crit, 0),
      soon: fmtNum(soon, 0),
      retired: fmtNum(ret, 0),
    });

    actionsEl.hidden = false;
    tbody.innerHTML = scanResult.alerts
      .map(({ token, match }) => `
        <tr data-uid="${escapeHtml(match.uid)}" tabindex="0">
          <td><code>${escapeHtml(token)}</code></td>
          <td><code>${escapeHtml(match.id)}</code></td>
          <td>${escapeHtml(match.platform)}</td>
          <td>${urgencyBadge(match.urgency)}</td>
          <td class="mono">${escapeHtml(match.shutdown_date)}</td>
          <td><code>${escapeHtml(match.replacement_model)}</code>${(() => { const d = getMigrationCostDelta(match); if (!d) return ""; const cls = d.pctDelta !== null ? (d.pctDelta < 0 ? "cross-pill-save" : (d.pctDelta > 0 ? "cross-pill-up" : "cross-pill-muted")) : "cross-pill-muted"; return `<span class="cross-pill ${cls}">${escapeHtml(d.label)}</span>`; })()}</td>
        </tr>
      `)
      .join("");
  }

  function openModal(model) {
    lastFocusedBeforeModal = document.activeElement;
    state.modalModel = model;
    document.getElementById("modal-provider").textContent = `${model.provider} · ${model.platform}`;
    document.getElementById("modal-title").textContent = model.name;
    document.getElementById("modal-id").textContent = model.id;

    const items = [
      [t("modal_provider"), model.provider],
      [t("modal_platform"), model.is_api === false ? `${model.platform} (${t("non_api_tag")})` : model.platform],
      [t("modal_family"), model.canonical_family],
      [t("modal_urgency"), t("filter_" + model.urgency)],
      [t("modal_shutdown"), model.shutdown_date],
      [t("modal_depr"), model.deprecation_date || "—"],
      [t("modal_countdown"), formatCountdown(model.days_remaining)],
      [t("modal_context"), fmtCtx(model.context_length)],
      [t("modal_sources"), (model.sources || []).join(", ") || "—"],
      [t("modal_replacement"), model.replacement_model],
    ];

    document.getElementById("modal-body").innerHTML = items
      .map(([label, val]) => `<div class="detail-item"><span>${escapeHtml(label)}</span><strong>${escapeHtml(val)}</strong></div>`)
      .join("");

    const noteText = state.lang === "es" ? model.migration_note_es : model.migration_note_en;
    document.getElementById("modal-audit").innerHTML = `
      <div class="audit-section">
        <h3>${escapeHtml(t("modal_note_title"))}</h3>
        <p class="audit-meta">${escapeHtml(noteText || "")}</p>
        <div class="modal-links-row">
          <a href="${escapeHtml(model.official_docs_url)}" target="_blank" rel="noopener noreferrer" class="audit-source-link">${escapeHtml(t("modal_docs_link"))}</a>
          <a href="${escapeHtml(model.pricing_radar_url)}" target="_blank" rel="noopener noreferrer" class="audit-source-link">${escapeHtml(t("modal_pricing_link"))}</a>
        </div>
      </div>
      ${(() => {
        const d = getMigrationCostDelta(model);
        if (!d) return "";
        const title = state.lang === "es" ? "Estimación de coste de migración (vía LLM Pricing Radar)" : "Migration Cost Estimate (via LLM Pricing Radar)";
        const cmp = d.oldPrice !== null
          ? `$${d.oldPrice.toFixed(2)}/1M → <strong>$${d.newPrice.toFixed(2)}/1M</strong> (${d.pctDelta > 0 ? "+" : ""}${d.pctDelta}%)`
          : `<strong>$${d.newPrice.toFixed(2)}/1M</strong> blended (${state.lang === "es" ? "reemplazo" : "replacement"})`;
        const io = `$${Number(d.newModel.input_per_1m || 0).toFixed(2)} in / $${Number(d.newModel.output_per_1m || 0).toFixed(2)} out`;
        return `<div class="audit-section"><h3>${title}</h3><div class="cross-alert-box"><div><strong>${escapeHtml(d.newModel.name)}</strong>: ${cmp}</div><div>${state.lang === "es" ? "Tarifa base:" : "Base rate:"} <span class="mono">${escapeHtml(io)}</span> ${state.lang === "es" ? "por 1M tokens" : "per 1M tokens"} — <a href="https://jdombriz.github.io/llm-pricing-radar/" target="_blank" rel="noopener noreferrer">LLM Pricing Radar ↗</a></div></div></div>`;
      })()}
    `;

    const pos = state.lastSortedRows.findIndex((x) => x.uid === model.uid);
    const posEl = document.getElementById("drawer-pos");
    if (posEl) posEl.textContent = pos >= 0 ? `${pos + 1} / ${state.lastSortedRows.length}` : "—";
    const pBtn = document.getElementById("drawer-prev"), nBtn = document.getElementById("drawer-next");
    if (pBtn) pBtn.disabled = pos <= 0;
    if (nBtn) nBtn.disabled = pos < 0 || pos >= state.lastSortedRows.length - 1;
    syncDrawerStarBtn();
    const nEl = document.getElementById("drawer-note");
    if (nEl) nEl.value = state.notes[model.uid] || "";
    document.getElementById("model-modal").hidden = false;
    document.getElementById("modal-close")?.focus();
  }

  function closeModelModal() {
    const modal = document.getElementById("model-modal");
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    if (lastFocusedBeforeModal && typeof lastFocusedBeforeModal.focus === "function") {
      lastFocusedBeforeModal.focus();
    }
    lastFocusedBeforeModal = null;
  }

  function buildShareUrl(includeStack = false) {
    const url = new URL(window.location.href);
    url.search = "";
    if (state.urgency !== "all") url.searchParams.set("urgency", state.urgency);
    if (state.platform) url.searchParams.set("platform", state.platform);
    if (state.provider) url.searchParams.set("provider", state.provider);
    if (state.multiCloudOnly) url.searchParams.set("mc", "1");
    if (state.search.trim()) url.searchParams.set("q", state.search.trim());
    if (includeStack) {
      const stackTxt = document.getElementById("checker-input")?.value.trim();
      if (stackTxt) url.searchParams.set("stack", stackTxt);
    }
    url.searchParams.set("lang", state.lang);
    return url.toString();
  }

  function applyUrlParams() {
    const params = new URLSearchParams(window.location.search);
    if (!params.toString()) return false;

    const langParam = params.get("lang");
    if (langParam === "en" || langParam === "es") {
      state.lang = langParam;
      applyStaticI18n();
    }
    if (params.has("urgency") && ["all", "critical", "soon", "planned", "retired"].includes(params.get("urgency"))) {
      state.urgency = params.get("urgency");
      document.querySelectorAll(".urg-btn").forEach((b) => b.classList.toggle("active", b.dataset.urgency === state.urgency));
    }
    if (params.has("platform")) {
      state.platform = params.get("platform");
      const pf = document.getElementById("platform-filter");
      if (pf) pf.value = state.platform;
    }
    if (params.has("provider")) {
      state.provider = params.get("provider");
      const prf = document.getElementById("provider-filter");
      if (prf) prf.value = state.provider;
    }
    if (params.get("mc") === "1") {
      state.multiCloudOnly = true;
      const mc = document.getElementById("mc-only-toggle");
      if (mc) mc.checked = true;
    }
    if (params.has("q")) {
      state.search = params.get("q");
      const si = document.getElementById("search-input");
      if (si) si.value = state.search;
    }
    const stackParam = params.get("stack");
    if (stackParam && CHECKER.scanStack) {
      const ci = document.getElementById("checker-input");
      if (ci) ci.value = stackParam;
      renderCheckerResults(CHECKER.scanStack(stackParam, state.latest.models));
      return true;
    }
    if (state.platform || state.provider || state.multiCloudOnly) state.filtersOpen = true;
    return Boolean(params.get("urgency") || params.get("q"));
  }

  function bindEvents() {
    document.querySelectorAll(".kpi-filter-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        if (btn.dataset.multicloud === "1") {
          state.multiCloudOnly = !state.multiCloudOnly;
          state.urgency = "all";
        } else {
          state.multiCloudOnly = false;
          state.urgency = btn.dataset.urgency || "all";
        }
        document.getElementById("mc-only-toggle").checked = state.multiCloudOnly;
        document.querySelectorAll(".urg-btn").forEach((b) => b.classList.toggle("active", b.dataset.urgency === state.urgency));
        renderKPIs();
        renderTable();
      });
    });

    document.getElementById("search-input").addEventListener("input", (e) => {
      state.search = e.target.value;
      renderTable();
    });
    document.getElementById("platform-filter").addEventListener("change", (e) => {
      state.platform = e.target.value;
      renderTable();
    });
    document.getElementById("provider-filter").addEventListener("change", (e) => {
      state.provider = e.target.value;
      renderTable();
    });
    document.getElementById("mc-only-toggle").addEventListener("change", (e) => {
      state.multiCloudOnly = e.target.checked;
      renderKPIs();
      renderTable();
    });

    document.querySelectorAll(".urg-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.urgency = btn.dataset.urgency;
        document.querySelectorAll(".urg-btn").forEach((b) => b.classList.toggle("active", b === btn));
        renderKPIs();
        renderTable();
      });
    });

    const resetFilters = () => {
      state.search = "";
      state.platform = "";
      state.provider = "";
      state.urgency = "all";
      state.multiCloudOnly = false;
      state.onlyWatchlist = false;
      document.getElementById("search-input").value = "";
      document.getElementById("platform-filter").value = "";
      document.getElementById("provider-filter").value = "";
      document.getElementById("mc-only-toggle").checked = false;
      document.querySelectorAll(".urg-btn").forEach((b) => b.classList.toggle("active", b.dataset.urgency === "all"));
      updateWatchlistBtn();
      updateFiltersToggleBtn();
      renderKPIs();
      renderTable();
    };
    document.getElementById("clear-filters-btn").addEventListener("click", resetFilters);

    document.querySelectorAll("th.sortable").forEach((th) => {
      th.addEventListener("click", () => {
        const key = th.dataset.sort;
        if (state.sortKey === key) {
          state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
        } else {
          state.sortKey = key;
          state.sortDir = "asc";
        }
        document.querySelectorAll("th.sortable").forEach((el) => {
          el.classList.remove("sort-asc", "sort-desc");
          if (el.dataset.sort === state.sortKey) {
            el.classList.add(state.sortDir === "asc" ? "sort-asc" : "sort-desc");
          }
        });
        renderTable();
      });
    });

    const openRowByUid = (uid) => {
      const m = getAllRecords().find((x) => x.uid === uid);
      if (m) openModal(m);
    };

    document.getElementById("models-tbody").addEventListener("click", (e) => {
      const starBtn = e.target.closest(".row-star-btn");
      if (starBtn) { e.stopPropagation(); toggleWatchlist(starBtn.dataset.starUid); return; }
      if (e.target.closest(".empty-clear-btn")) {
        resetFilters();
        return;
      }
      const icsBtn = e.target.closest(".row-ics-btn");
      if (icsBtn) {
        e.stopPropagation();
        const m = getAllRecords().find((x) => x.uid === icsBtn.dataset.uid);
        if (m) downloadIcs([m], `${m.id.replace(/[^a-zA-Z0-9._-]/g, "_")}.ics`);
        return;
      }
      const tr = e.target.closest("tr[data-uid]");
      if (tr) openRowByUid(tr.dataset.uid);
    });

    document.getElementById("models-tbody").addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      const tr = e.target.closest("tr[data-uid]");
      if (!tr) return;
      if (e.key === " ") e.preventDefault();
      openRowByUid(tr.dataset.uid);
    });

    // Stack Checker events
    const runScan = () => {
      if (!CHECKER.scanStack) return;
      const txt = document.getElementById("checker-input").value;
      renderCheckerResults(CHECKER.scanStack(txt, state.latest.models));
    };
    document.getElementById("checker-scan-btn").addEventListener("click", runScan);
    document.getElementById("checker-clear-btn").addEventListener("click", () => {
      document.getElementById("checker-input").value = "";
      document.getElementById("checker-results").hidden = true;
      state.lastScanResult = null;
    });
    document.querySelectorAll(".checker-preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.preset;
        const val = CHECKER.PRESETS?.[key] || "";
        document.getElementById("checker-input").value = val;
        runScan();
      });
    });
    document.getElementById("checker-tbody").addEventListener("click", (e) => {
      const tr = e.target.closest("tr[data-uid]");
      if (tr) openRowByUid(tr.dataset.uid);
    });
    document.getElementById("checker-copy-md-btn").addEventListener("click", async () => {
      if (!state.lastScanResult || !CHECKER.buildMarkdownReport) return;
      try {
        await navigator.clipboard.writeText(CHECKER.buildMarkdownReport(state.lastScanResult, getMigrationCostDelta));
        const btn = document.getElementById("checker-copy-md-btn");
        btn.textContent = t("checker_copied");
        setTimeout(() => { btn.textContent = t("checker_copy_md"); }, 1600);
      } catch (_) {}
    });
    document.getElementById("checker-ics-btn").addEventListener("click", () => {
      if (!state.lastScanResult) return;
      downloadIcs(state.lastScanResult.alerts.map((a) => a.match), "stack-deprecation-alerts.ics");
    });
    document.getElementById("checker-share-btn").addEventListener("click", async () => {
      const url = buildShareUrl(true);
      try { window.history.replaceState(null, "", url); } catch (_) {}
      let copied = false;
      try {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(url);
          copied = true;
        }
      } catch (_) {}
      const btn = document.getElementById("checker-share-btn");
      btn.textContent = copied ? t("checker_share_copied") : t("checker_share_updated");
      setTimeout(() => { btn.textContent = t("checker_share"); }, 1800);
    });

    document.getElementById("export-90d-ics-btn").addEventListener("click", () => {
      const next90 = state.latest.models.filter((m) => m.is_api !== false && m.days_remaining >= 0 && m.days_remaining <= 90);
      downloadIcs(next90, "ai-deprecations-next-90d.ics");
    });

    document.getElementById("share-view-btn").addEventListener("click", async () => {
      const url = buildShareUrl(false);
      try { window.history.replaceState(null, "", url); } catch (_) {}
      let copied = false;
      try {
        if (navigator.clipboard?.writeText) {
          await navigator.clipboard.writeText(url);
          copied = true;
        }
      } catch (_) {}
      const span = document.querySelector("#share-view-btn [data-i18n]");
      if (span) {
        span.textContent = copied ? t("checker_share_copied") : t("checker_share_updated");
        setTimeout(() => { span.textContent = t("share_view"); }, 1800);
      }
    });

    document.getElementById("changelog-toggle").addEventListener("click", (ev) => {
      const btn = ev.currentTarget;
      const expanded = btn.getAttribute("aria-expanded") === "true";
      btn.setAttribute("aria-expanded", String(!expanded));
      document.getElementById("changelog-body").hidden = expanded;
    });

    document.addEventListener("click", (e) => {
      const dd = document.getElementById("data-dropdown");
      if (dd && dd.open && !dd.contains(e.target)) dd.open = false;
    });

    const modal = document.getElementById("model-modal");
    document.getElementById("modal-close").addEventListener("click", closeModelModal);
    modal.addEventListener("click", (e) => { if (e.target === modal) closeModelModal(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) closeModelModal(); });
    document.getElementById("modal-ics-btn").addEventListener("click", () => {
      if (state.modalModel) downloadIcs([state.modalModel], `${state.modalModel.id.replace(/[^a-zA-Z0-9._-]/g, "_")}.ics`);
    });
    document.getElementById("modal-copy-id").addEventListener("click", async () => {
      const idText = document.getElementById("modal-id").textContent;
      if (await copyTextResilient(idText)) {
        const btn = document.getElementById("modal-copy-id");
        btn.textContent = t("copied");
        setTimeout(() => { btn.textContent = t("copy_id"); }, 1400);
      }
    });

    // v3 collapsible filters, watchlist, drawer stepping, notes, scroll & keys
    document.getElementById("btn-toggle-filters").addEventListener("click", () => { state.filtersOpen = !state.filtersOpen; updateFiltersToggleBtn(); });
    document.getElementById("btn-watchlist-filter").addEventListener("click", () => { state.onlyWatchlist = !state.onlyWatchlist; updateWatchlistBtn(); renderTable(); });
    document.getElementById("drawer-star-btn").addEventListener("click", () => { if (state.modalModel) toggleWatchlist(state.modalModel.uid); });
    document.getElementById("drawer-prev").addEventListener("click", () => stepDrawer(-1));
    document.getElementById("drawer-next").addEventListener("click", () => stepDrawer(1));
    document.getElementById("drawer-note").addEventListener("input", (e) => {
      if (!state.modalModel) return;
      const v = String(e.target.value || "").trim();
      if (v) state.notes[state.modalModel.uid] = v;
      else delete state.notes[state.modalModel.uid];
      safeStorageSet(NOTES_KEY, JSON.stringify(state.notes));
      renderTable();
    });
    const wlModal = document.getElementById("modal-watchlist-export");
    const wlArea = document.getElementById("wl-export-textarea");
    const wlFb = document.getElementById("wl-export-feedback");
    const closeWl = () => { wlModal.hidden = true; };
    document.getElementById("btn-export-watchlist").addEventListener("click", () => { wlArea.value = buildMigrationPlanMarkdown(); wlFb.hidden = true; wlModal.hidden = false; });
    document.getElementById("wl-export-close").addEventListener("click", closeWl);
    document.getElementById("wl-export-close-2").addEventListener("click", closeWl);
    wlModal.addEventListener("click", (e) => { if (e.target === wlModal) closeWl(); });
    document.getElementById("wl-export-copy").addEventListener("click", async () => { wlFb.textContent = (await copyTextResilient(wlArea.value)) ? t("copied") : "Ctrl/Cmd+C"; wlFb.hidden = false; });
    document.getElementById("wl-export-download").addEventListener("click", () => {
      const blob = new Blob([wlArea.value], { type: "text/markdown;charset=utf-8" });
      const u = URL.createObjectURL(blob); const el = document.createElement("a");
      el.href = u; el.download = `ai-deprecation-plan-${state.latest?.summary?.date || "radar"}.md`;
      document.body.appendChild(el); el.click(); el.remove(); setTimeout(() => URL.revokeObjectURL(u), 1000);
    });
    window.addEventListener("scroll", () => {
      const max = Math.max(1, document.documentElement.scrollHeight - document.documentElement.clientHeight);
      document.getElementById("read-progress-fill").style.width = `${Math.min(100, Math.max(0, (window.scrollY / max) * 100)).toFixed(1)}%`;
      document.getElementById("btn-back-to-top").hidden = window.scrollY < 480;
    }, { passive: true });
    document.getElementById("btn-back-to-top").addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
    document.addEventListener("keydown", (e) => {
      const tag = document.activeElement ? document.activeElement.tagName : "";
      const typing = tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT";
      if (e.key === "Escape") { closeWl(); return; }
      if (typing || e.ctrlKey || e.metaKey || e.altKey) return;
      if (!modal.hidden && (e.key === "ArrowLeft" || e.key === "ArrowRight")) { e.preventDefault(); stepDrawer(e.key === "ArrowRight" ? 1 : -1); }
      else if (e.key === "/") { e.preventDefault(); document.getElementById("search-input").focus(); }
      else if (e.key === "?") { e.preventDefault(); document.getElementById("guide-open-btn")?.click(); }
    });
  }

  function initBriefing(skipAutoOpen = false) {
    const modal = document.getElementById("briefing-modal");
    const dontShow = document.getElementById("briefing-dont-show");
    const openBtn = document.getElementById("guide-open-btn");
    const closeBtn = document.getElementById("briefing-close");
    const startBtn = document.getElementById("briefing-start");
    if (!modal || !dontShow) return;

    const persistPref = () => {
      if (dontShow.checked) safeStorageSet("adr-hide-briefing", "1");
      else safeStorageRemove("adr-hide-briefing");
    };
    const openBriefing = () => {
      lastFocusedBeforeBriefing = document.activeElement;
      dontShow.checked = safeStorageGet("adr-hide-briefing") === "1";
      modal.hidden = false;
      closeBtn?.focus();
    };
    const closeBriefing = () => {
      persistPref();
      modal.hidden = true;
      if (lastFocusedBeforeBriefing && typeof lastFocusedBeforeBriefing.focus === "function") {
        lastFocusedBeforeBriefing.focus();
      }
      lastFocusedBeforeBriefing = null;
    };

    dontShow.addEventListener("change", persistPref);
    openBtn?.addEventListener("click", openBriefing);
    closeBtn?.addEventListener("click", closeBriefing);
    startBtn?.addEventListener("click", closeBriefing);
    modal.addEventListener("click", (e) => { if (e.target === modal) closeBriefing(); });
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) closeBriefing(); });

    if (!skipAutoOpen && safeStorageGet("adr-hide-briefing") !== "1") {
      openBriefing();
    }
  }

  async function boot() {
    initTheme();
    initLang();
    await loadData();
    populateDropdowns();
    const hasUrlState = applyUrlParams();
    initBriefing(hasUrlState);
    renderKPIs();
    renderMultiCloud();
    renderChangelog();
    renderCharts();
    bindEvents();
    renderTable();
    loadCrossPricingData();
  }

  boot().catch((err) => {
    console.error("Failed to initialize AI Deprecation Radar:", err);
    const statusText = document.querySelector("#last-updated-badge .status-text");
    if (statusText) statusText.textContent = state.lang === "es" ? "Error de carga" : "Load error";
  });
})();
