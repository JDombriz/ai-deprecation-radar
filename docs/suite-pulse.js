(function () {
  "use strict";

  if (!/^https?:$/.test(window.location.protocol)) return;

  const CACHE_KEY = "ai-radar-suite-pulse-v1";
  const TTL_MS = 15 * 60 * 1000;

  function applyPulse(pulse) {
    if (!pulse || typeof pulse !== "object") return;

    const statusTab = document.querySelector('.suite-tab[href*="ai-status-radar"]');
    if (statusTab && pulse.status && !statusTab.querySelector(".pulse-dot")) {
      const st = pulse.status;
      const dot = document.createElement("span");
      const cls = st.outage > 0 ? "pulse-err" : (st.degraded > 0 ? "pulse-warn" : "pulse-ok");
      dot.className = "pulse-dot " + cls;
      const label = st.outage > 0
        ? st.outage + " outage(s)"
        : (st.degraded > 0 ? st.degraded + " degraded" : "All operational (" + st.uptime + "% 30d)");
      dot.title = "Status Radar: " + label;
      statusTab.title = "Status Radar: " + label;
      statusTab.appendChild(dot);
    }

    const deprTab = document.querySelector('.suite-tab[href*="ai-deprecation-radar"]');
    if (deprTab && pulse.depr && pulse.depr.critical > 0 && !deprTab.querySelector(".pulse-pill")) {
      const pill = document.createElement("span");
      pill.className = "pulse-pill";
      pill.textContent = String(pulse.depr.critical);
      const label = pulse.depr.critical + " critical deprecations (≤30d)";
      pill.title = label;
      deprTab.title = label;
      deprTab.appendChild(pill);
    }
  }

  async function fetchJson(url) {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 4000);
    try {
      const resp = await fetch(url, { signal: ctrl.signal });
      if (!resp.ok) return null;
      return await resp.json();
    } catch (_err) {
      return null;
    } finally {
      clearTimeout(timer);
    }
  }

  async function loadPulse() {
    try {
      const cached = JSON.parse(sessionStorage.getItem(CACHE_KEY) || "null");
      if (cached && Date.now() - cached.ts < TTL_MS && cached.data) {
        applyPulse(cached.data);
        return;
      }
    } catch (_err) {}

    const [statusData, deprData, newsIdx] = await Promise.all([
      fetchJson("/ai-status-radar/data/latest.json"),
      fetchJson("/ai-deprecation-radar/data/latest.json"),
      fetchJson("/ai-news-radar/data/index.json"),
    ]);

    const data = {};
    if (statusData && statusData.summary) {
      data.status = {
        degraded: Number(statusData.summary.degraded_count || 0),
        outage: Number(statusData.summary.outage_count || 0),
        uptime: statusData.summary.avg_uptime_30d_pct || "—",
      };
    }
    if (deprData && deprData.summary && deprData.summary.urgency_counts) {
      data.depr = {
        critical: Number(deprData.summary.urgency_counts.critical || 0),
      };
    }
    if (newsIdx && newsIdx.latestDaily) {
      data.news = { latest: newsIdx.latestDaily };
    }

    if (Object.keys(data).length > 0) {
      try {
        sessionStorage.setItem(CACHE_KEY, JSON.stringify({ ts: Date.now(), data }));
      } catch (_err) {}
      applyPulse(data);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", loadPulse);
  } else {
    loadPulse();
  }
})();
