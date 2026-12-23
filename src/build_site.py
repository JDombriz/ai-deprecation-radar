"""Export open-data JSON/CSV/RSS artifacts and offline bootstrap bundle for docs/."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

SITE_URL = "https://jdombriz.github.io/ai-deprecation-radar/"

CSV_COLUMNS = [
    "uid",
    "id",
    "name",
    "canonical_family",
    "provider",
    "platform",
    "surface",
    "is_api",
    "mode",
    "context_length",
    "deprecation_date",
    "shutdown_date",
    "days_remaining",
    "urgency",
    "status",
    "multi_cloud",
    "replacement_model",
    "official_docs_url",
    "sources",
]


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _write_csv(path: Path, models: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for model in models:
            row = {col: model.get(col, "") for col in CSV_COLUMNS}
            row["surface"] = model.get("surface", "api")
            row["is_api"] = model.get("is_api", True)
            if isinstance(row.get("sources"), list):
                row["sources"] = "|".join(row["sources"])
            writer.writerow(row)


def build_rss_feed(latest: dict[str, Any], changelog: list[dict[str, Any]]) -> str:
    """Generate a valid RSS 2.0 XML feed for upcoming critical/soon retirements."""
    summary = latest.get("summary") or {}
    updated_at = summary.get("updated_at") or ""
    urgent_models = [
        m for m in (latest.get("models") or [])
        if m.get("is_api", True) and m.get("urgency") in ("critical", "soon")
    ][:30]

    items_xml: list[str] = []
    for m in urgent_models:
        title = xml_escape(
            f"[{m['urgency'].upper()}] {m['provider']} ({m['platform']}): {m['id']} — {m['shutdown_date']}"
        )
        desc = xml_escape(
            f"Shutdown: {m['shutdown_date']} ({m['days_remaining']} days remaining). "
            f"Recommended replacement: {m.get('replacement_model', '')}. "
            f"{m.get('migration_note_en', '')}"
        )
        link = xml_escape(m.get("official_docs_url") or SITE_URL)
        guid = xml_escape(f"{m['uid']}::{m['shutdown_date']}")
        items_xml.append(
            "    <item>\n"
            f"      <title>{title}</title>\n"
            f"      <link>{link}</link>\n"
            f"      <guid isPermaLink=\"false\">{guid}</guid>\n"
            f"      <description>{desc}</description>\n"
            "    </item>"
        )

    if not items_xml and changelog:
        latest_cl = changelog[0]
        title = xml_escape(f"AI Deprecation Radar Snapshot — {latest_cl.get('date', '')}")
        desc = xml_escape(f"Tracked models: {summary.get('total_tracked', 0)}.")
        items_xml.append(
            "    <item>\n"
            f"      <title>{title}</title>\n"
            f"      <link>{xml_escape(SITE_URL)}</link>\n"
            f"      <guid isPermaLink=\"false\">{xml_escape(latest_cl.get('date', 'snapshot'))}</guid>\n"
            f"      <description>{desc}</description>\n"
            "    </item>"
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0">\n'
        "  <channel>\n"
        "    <title>AI Deprecation Radar</title>\n"
        f"    <link>{xml_escape(SITE_URL)}</link>\n"
        "    <description>Upcoming AI model deprecations and retirements across providers and clouds.</description>\n"
        f"    <lastBuildDate>{xml_escape(updated_at)}</lastBuildDate>\n"
        + "\n".join(items_xml)
        + "\n  </channel>\n</rss>\n"
    )


def build_site_artifacts(
    latest: dict[str, Any],
    changelog: list[dict[str, Any]],
    history: list[dict[str, Any]],
    data_dir: Path = Path("data"),
    docs_dir: Path = Path("docs"),
) -> None:
    """Write ``latest.json``, ``deprecations.csv``, ``changelog.json``, ``history.json``, ``feed.xml``, and ``bootstrap.js``."""
    docs_data_dir = docs_dir / "data"
    rss_xml = build_rss_feed(latest, changelog)

    for target_dir in (data_dir, docs_data_dir):
        _write_json(target_dir / "latest.json", latest)
        _write_json(target_dir / "changelog.json", changelog)
        _write_json(target_dir / "history.json", history)
        _write_csv(target_dir / "deprecations.csv", latest["models"])
        target_dir.mkdir(parents=True, exist_ok=True)
        (target_dir / "feed.xml").write_text(rss_xml, encoding="utf-8")

    bootstrap_payload = {
        "latest": latest,
        "changelog": changelog,
        "history": history,
    }
    bootstrap_path = docs_data_dir / "bootstrap.js"
    bootstrap_path.parent.mkdir(parents=True, exist_ok=True)
    bootstrap_path.write_text(
        "window.__AI_DEPRECATION_BOOTSTRAP__ = "
        + json.dumps(bootstrap_payload, ensure_ascii=False)
        + ";\n",
        encoding="utf-8",
    )
