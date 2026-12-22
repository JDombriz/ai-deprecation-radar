<img src="docs/assets/logo.png" alt="AI Deprecation Radar" width="56" align="left" />

# AI Deprecation Radar

[![Live Dashboard](https://img.shields.io/badge/Live%20Dashboard-GitHub%20Pages-DDFF55?style=for-the-badge&logo=githubpages&logoColor=002233&labelColor=002233)](https://jdombriz.github.io/ai-deprecation-radar/)
[![Daily Lifecycle Sync](https://github.com/JDombriz/ai-deprecation-radar/actions/workflows/update-deprecations.yml/badge.svg)](https://github.com/JDombriz/ai-deprecation-radar/actions/workflows/update-deprecations.yml)
[![Python 3.10+ stdlib](https://img.shields.io/badge/Python-3.10%2B%20(stdlib%20only)-11425D?style=flat-square&logo=python&logoColor=F6F2E8)](src/pipeline.py)
[![License: MIT](https://img.shields.io/badge/License-MIT-C0D6EA?style=flat-square)](LICENSE)

Automated daily tracker for AI model deprecation dates, shutdown countdowns, multi-cloud retirement windows, and migration paths—combining **LiteLLM's lifecycle map**, **OpenRouter's live models API**, **`models.dev`**, and curated official provider schedules at **zero cost**.

**[Open Live Dashboard → https://jdombriz.github.io/ai-deprecation-radar/](https://jdombriz.github.io/ai-deprecation-radar/)**

---

## Key Features

- **Zero-Dependency Python ETL (`src/`):** Pure Python 3.10+ standard library (`urllib`, `json`, `csv`, `xml.sax.saxutils`). Detects cloud platform (`Direct API`, `AWS Bedrock`, `Azure OpenAI`, `Vertex AI`, `OpenRouter`), groups cross-cloud model families (`multi_cloud_groups`), classifies urgency (`critical ≤30d`, `soon 31–90d`, `planned >90d`, `retired`), tracks daily date changes with idempotent same-day merging, and exports JSON, CSV, RSS 2.0 (`feed.xml`), and offline `bootstrap.js`.
- **Interactive Urgency Triage & Multi-Cloud Comparison (`docs/`):**
  - Clickable traffic-light KPI cards (`Critical`, `Soon`, `Planned`, `Retired`, `Multi-Cloud Families`).
  - Side-by-side multi-cloud comparison showing extra grace days on AWS Bedrock, Azure OpenAI, or Vertex AI vs. direct APIs.
- **100% Client-Side Stack Checker (`docs/checker.js`):** Paste model IDs, `.env`, JSON, YAML, or code snippets to generate a Markdown migration report, `.ics` calendar alerts, and shareable `?stack=...` URLs.
- **Bilingual `EN | ES` + MP206 Dark/Light Theme:** Modular JS without bundlers (`i18n.js`, `charts.js`, `checker.js`, `app.js`), keyboard accessibility, `.ics` exports, and direct cross-links to [LLM Pricing Radar](https://jdombriz.github.io/llm-pricing-radar/), [AI Status Radar](https://jdombriz.github.io/ai-status-radar/), [AI News Radar](https://jdombriz.github.io/ai-news-radar/), and [AI Atlas](https://jdombriz.github.io/ai-atlas/).

## Open Data & RSS Endpoints

Updated daily at `06:30 UTC` via GitHub Actions:

| Dataset | Format | Live URL |
|:--|:--|:--|
| Normalized deprecations & KPIs | JSON | [`latest.json`](https://jdombriz.github.io/ai-deprecation-radar/data/latest.json) |
| Full deprecation schedule | CSV | [`deprecations.csv`](https://jdombriz.github.io/ai-deprecation-radar/data/deprecations.csv) |
| Daily announcement & date diffs | JSON | [`changelog.json`](https://jdombriz.github.io/ai-deprecation-radar/data/changelog.json) |
| Historical market snapshots | JSON | [`history.json`](https://jdombriz.github.io/ai-deprecation-radar/data/history.json) |
| Critical & upcoming alerts | RSS 2.0 | [`feed.xml`](https://jdombriz.github.io/ai-deprecation-radar/data/feed.xml) |

## Local Verification

```bash
python3 -m py_compile src/*.py tests/*.py
python3 -m unittest discover -s tests -v
python3 -m src.pipeline
node --check docs/i18n.js && node --check docs/charts.js && node --check docs/checker.js && node --check docs/app.js && node --check docs/data/bootstrap.js
```

Open `docs/index.html` directly in any browser (offline-ready via `docs/data/bootstrap.js`) or serve with `python3 -m http.server -d docs 8080`.

## License

MIT — see [LICENSE](LICENSE).
