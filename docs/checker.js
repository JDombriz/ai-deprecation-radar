(function () {
  "use strict";

  const PRESETS = {
    openai: "gpt-4o\ngpt-4o-mini-2024-07-18\no3\ngpt-4.1-nano",
    claude: "claude-sonnet-4-5-20250929\nbedrock/anthropic.claude-sonnet-4-5-20250929-v1:0\nvertex_ai/claude-sonnet-4-5@20250929",
    gemini: "gemini-2.5-flash-lite\ngemini-2.0-flash\ngemini-1.5-pro",
  };

  function extractTokens(rawText) {
    const matches = String(rawText || "").match(/[a-zA-Z0-9][a-zA-Z0-9._:/@-]{2,}/g) || [];
    const seen = new Set();
    const out = [];
    for (const tok of matches) {
      const clean = tok.replace(/^['"`]+|['"`,;]+$/g, "");
      if (clean.length < 3 || seen.has(clean.toLowerCase())) continue;
      seen.add(clean.toLowerCase());
      out.push(clean);
    }
    return out;
  }

  function stripToFamily(token) {
    return String(token || "")
      .trim()
      .toLowerCase()
      .replace(/^(bedrock\/anthropic\.|bedrock\/meta\.|bedrock\/|azure_ai\/|azure\/|vertex_ai\/|openrouter\/|openai\/|anthropic\/|google\/|gemini\/|mistralai\/|deepseek\/|qwen\/)/, "")
      .replace(/(-v\d+:\d+|:\d+|@default)$/, "")
      .split(":")[0]
      .replace("@", "-");
  }

  function scanStack(rawText, models) {
    const tokens = extractTokens(rawText);
    const byId = new Map();
    const byFamily = new Map();

    for (const m of models) {
      byId.set(m.id.toLowerCase(), m);
      if (m.is_api === false) continue;
      const fam = (m.canonical_family || "").toLowerCase();
      if (fam) {
        if (!byFamily.has(fam)) byFamily.set(fam, []);
        byFamily.get(fam).push(m);
      }
    }

    const alerts = [];
    const seenUids = new Set();

    for (const tok of tokens) {
      const low = tok.toLowerCase();
      const exact = byId.get(low);
      if (exact && !seenUids.has(exact.uid)) {
        seenUids.add(exact.uid);
        alerts.push({ token: tok, match: exact });
        continue;
      }

      const famKey = stripToFamily(tok);
      const famMatches = byFamily.get(famKey);
      if (famMatches && famMatches.length) {
        const sorted = [...famMatches].sort((a, b) => a.days_remaining - b.days_remaining);
        for (const m of sorted.slice(0, 2)) {
          if (!seenUids.has(m.uid)) {
            seenUids.add(m.uid);
            alerts.push({ token: tok, match: m });
          }
        }
      }
    }

    alerts.sort((a, b) => {
      const am = a.match;
      const bm = b.match;
      const aRet = am.days_remaining < 0 ? 1 : 0;
      const bRet = bm.days_remaining < 0 ? 1 : 0;
      if (aRet !== bRet) return aRet - bRet;
      return am.days_remaining - bm.days_remaining;
    });

    return { tokens, alerts };
  }

  function buildMarkdownReport(scanResult, costLookup) {
    const hasCost = typeof costLookup === "function";
    const lines = [
      "# AI Deprecation Radar — Stack Migration Audit",
      "",
      `Scanned tokens: **${scanResult.tokens.length}** | Matched lifecycle alerts: **${scanResult.alerts.length}**`,
      "",
      hasCost
        ? "| Token | Matched ID | Platform | Status | Shutdown | Replacement | Est. Cost Delta |"
        : "| Token | Matched ID | Platform | Status | Shutdown | Replacement |",
      hasCost
        ? "|:--|:--|:--|:--|:--|:--|:--|"
        : "|:--|:--|:--|:--|:--|:--|",
    ];
    for (const { token, match } of scanResult.alerts) {
      const delta = hasCost ? costLookup(match) : null;
      const costCell = delta ? ` | ${delta.label}` : (hasCost ? " | —" : "");
      lines.push(
        `| \`${token}\` | \`${match.id}\` | ${match.platform} | ${match.urgency.toUpperCase()} | ${match.shutdown_date} | \`${match.replacement_model}\`${costCell} |`
      );
    }
    return lines.join("\n");
  }

  window.ADR_CHECKER = {
    PRESETS,
    scanStack,
    buildMarkdownReport,
  };
})();
