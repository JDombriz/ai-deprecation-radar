"""Unit tests for AI Deprecation Radar ETL pipeline."""

from __future__ import annotations

import csv
import json
import struct
import tempfile
import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from src.build_site import build_site_artifacts
from src.diff_engine import compute_diff, update_changelog, update_history
from src.fetch import fetch_litellm_catalog, fetch_models_dev, fetch_openrouter_models
from src.normalize import classify_urgency, extract_canonical_family, normalize_deprecations


class TestNormalizeDeprecations(unittest.TestCase):
    def test_multi_source_normalization_urgency_and_multi_cloud(self) -> None:
        fixed_now = datetime(2026, 12, 15, 6, 30, tzinfo=timezone.utc)
        litellm = {
            "sample_spec": {"deprecation_date": "2026-01-01"},
            "gpt-4o": {
                "litellm_provider": "openai",
                "deprecation_date": "2027-01-10",
                "max_input_tokens": 128000,
                "mode": "chat",
            },
            "azure/gpt-4o": {
                "litellm_provider": "azure",
                "deprecation_date": "2027-03-31",
                "max_input_tokens": 128000,
            },
            "bedrock/anthropic.claude-3-5-sonnet-20240620-v1:0": {
                "litellm_provider": "bedrock",
                "deprecation_date": "2026-12-30",
                "mode": "chat",
            },
            "anthropic/claude-3-5-sonnet-20240620": {
                "litellm_provider": "anthropic",
                "deprecation_date": "2026-11-01",
                "mode": "chat",
            },
            "broken-date-model": {
                "litellm_provider": "openai",
                "deprecation_date": "not-a-date",
            },
        }
        openrouter = [
            {
                "id": "mistralai/codestral-2508",
                "name": "Mistral: Codestral 2508",
                "context_length": 256000,
                "expiration_date": "2027-02-15",
            },
            {
                "id": "openai/gpt-5",
                "name": "GPT-5",
                "context_length": 400000,
            },
        ]
        curated = {
            "official_docs": {
                "openai": "https://platform.openai.com/docs/deprecations",
                "bedrock": "https://docs.aws.amazon.com/bedrock/latest/userguide/model-lifecycle.html",
            },
            "replacements": [
                {
                    "pattern": "gpt-4o",
                    "replacement": "gpt-4.1 / gpt-5",
                    "note_en": "Migrate to gpt-4.1.",
                    "note_es": "Migra a gpt-4.1.",
                }
            ],
            "curated_entries": [],
        }

        res = normalize_deprecations(
            litellm_catalog=litellm,
            openrouter_models=openrouter,
            models_dev={},
            curated=curated,
            now=fixed_now,
        )
        models = {m["uid"]: m for m in res["models"]}

        self.assertEqual(res["summary"]["total_tracked"], 5)
        self.assertEqual(models["direct::gpt-4o"]["urgency"], "critical")  # 26 days
        self.assertEqual(models["azure::azure/gpt-4o"]["urgency"], "planned")  # 106 days
        self.assertEqual(models["direct::anthropic/claude-3-5-sonnet-20240620"]["urgency"], "retired")
        self.assertEqual(models["openrouter::mistralai/codestral-2508"]["urgency"], "soon")  # 62 days

        self.assertTrue(models["direct::gpt-4o"]["multi_cloud"])
        self.assertEqual(models["direct::gpt-4o"]["replacement_model"], "gpt-4.1 / gpt-5")
        self.assertEqual(res["summary"]["multi_cloud_families_count"], 2)

        sonnet_group = next(
            g for g in res["multi_cloud_groups"] if g["canonical_family"] == "claude-3-5-sonnet-20240620"
        )
        self.assertEqual(sonnet_group["spread_days"], 59)

    def test_canonical_family_and_urgency_boundaries(self) -> None:
        self.assertEqual(
            extract_canonical_family("bedrock/anthropic.claude-sonnet-4-5-20250929-v1:0"),
            "claude-sonnet-4-5-20250929",
        )
        self.assertEqual(classify_urgency(-1), "retired")
        self.assertEqual(classify_urgency(0), "critical")
        self.assertEqual(classify_urgency(30), "critical")
        self.assertEqual(classify_urgency(31), "soon")
        self.assertEqual(classify_urgency(90), "soon")
        self.assertEqual(classify_urgency(91), "planned")


class TestDiffEngine(unittest.TestCase):
    def test_diff_date_changes_same_day_merge_and_truncation(self) -> None:
        day1 = {
            "summary": {
                "date": "2026-12-14",
                "updated_at": "2026-12-14T06:30:00Z",
                "total_tracked": 1,
                "upcoming_count": 1,
                "retired_count": 0,
                "urgency_counts": {"critical": 1, "soon": 0, "planned": 0, "retired": 0},
                "platform_count": 1,
                "multi_cloud_families_count": 0,
            },
            "models": [
                {
                    "uid": "direct::gpt-4o",
                    "id": "gpt-4o",
                    "name": "GPT-4o",
                    "provider": "OpenAI",
                    "platform": "Direct API",
                    "shutdown_date": "2027-01-14",
                    "urgency": "critical",
                }
            ],
        }
        base_diff = compute_diff(None, day1)
        self.assertTrue(base_diff["is_baseline"])

        day2 = {
            "summary": {**day1["summary"], "date": "2026-12-15", "updated_at": "2026-12-15T06:30:00Z"},
            "models": [
                {
                    "uid": "direct::gpt-4o",
                    "id": "gpt-4o",
                    "name": "GPT-4o",
                    "provider": "OpenAI",
                    "platform": "Direct API",
                    "shutdown_date": "2027-01-01",
                    "urgency": "retired",
                },
                {
                    "uid": "azure::azure/gpt-4o",
                    "id": "azure/gpt-4o",
                    "name": "Azure GPT-4o",
                    "provider": "OpenAI",
                    "platform": "Azure OpenAI",
                    "shutdown_date": "2027-03-31",
                    "urgency": "planned",
                },
            ],
        }
        diff2 = compute_diff(day1, day2)
        self.assertEqual(len(diff2["added"]), 1)
        self.assertEqual(diff2["date_changes"][0]["direction"], "accelerated")
        self.assertEqual(diff2["date_changes"][0]["delta_days"], -13)
        self.assertEqual(len(diff2["newly_retired"]), 1)

        # Same-day empty rerun preserves earlier events
        empty_rerun = {
            "date": "2026-12-15",
            "updated_at": "2026-12-15T12:00:00Z",
            "is_baseline": False,
            "added": [],
            "removed": [],
            "date_changes": [],
            "newly_retired": [],
            "stats": {"added_count": 0, "removed_count": 0, "date_changes_count": 0, "newly_retired_count": 0},
        }
        cl = update_changelog([base_diff], diff2, max_days=2)
        cl = update_changelog(cl, empty_rerun, max_days=2)
        self.assertEqual(len(cl), 2)
        self.assertEqual(len(cl[0]["added"]), 1)
        self.assertEqual(len(cl[0]["date_changes"]), 1)

        hist = update_history([], day1["summary"], max_days=1)
        hist = update_history(hist, day2["summary"], max_days=1)
        self.assertEqual([h["date"] for h in hist], ["2026-12-15"])


class TestBuildSiteAndFetch(unittest.TestCase):
    def test_build_site_exports_json_csv_rss_and_bootstrap(self) -> None:
        latest = {
            "summary": {"date": "2026-12-15", "updated_at": "2026-12-15T06:30:00Z", "total_tracked": 1},
            "multi_cloud_groups": [],
            "models": [
                {
                    "uid": "direct::gpt-4o",
                    "id": "gpt-4o",
                    "name": "OpenAI: GPT-4o",
                    "canonical_family": "gpt-4o",
                    "provider": "OpenAI",
                    "platform": "Direct API",
                    "mode": "chat",
                    "context_length": 128000,
                    "deprecation_date": "2026-10-14",
                    "shutdown_date": "2027-01-14",
                    "days_remaining": 30,
                    "urgency": "critical",
                    "status": "deprecated",
                    "multi_cloud": False,
                    "replacement_model": "gpt-4.1 / gpt-5",
                    "migration_note_en": "Migrate & verify <schemas>.",
                    "official_docs_url": "https://platform.openai.com/docs/deprecations",
                    "sources": ["LiteLLM", "Curated Official"],
                }
            ],
        }
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data_dir = root / "data"
            docs_dir = root / "docs"
            build_site_artifacts(latest, [{"date": "2026-12-15"}], [{"date": "2026-12-15"}], data_dir, docs_dir)

            with (docs_dir / "data" / "deprecations.csv").open(encoding="utf-8") as fh:
                rows = list(csv.DictReader(fh))
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["sources"], "LiteLLM|Curated Official")

            rss_text = (docs_dir / "data" / "feed.xml").read_text(encoding="utf-8")
            parsed_xml = ET.fromstring(rss_text)
            self.assertEqual(parsed_xml.tag, "rss")

            bootstrap = (docs_dir / "data" / "bootstrap.js").read_text(encoding="utf-8")
            payload = json.loads(bootstrap[len("window.__AI_DEPRECATION_BOOTSTRAP__ = "):-2])
            self.assertEqual(payload["latest"]["models"][0]["uid"], "direct::gpt-4o")

    def test_fetch_degrades_gracefully_on_network_error(self) -> None:
        with patch("src.fetch.fetch_json", side_effect=TimeoutError("timeout")):
            ll, ok1 = fetch_litellm_catalog()
            or_m, ok2 = fetch_openrouter_models()
            md, ok3 = fetch_models_dev()
        self.assertEqual((ll, ok1), ({}, False))
        self.assertEqual((or_m, ok2), ([], False))
        self.assertEqual((md, ok3), ({}, False))


class TestSuiteAssetsInvariants(unittest.TestCase):
    @staticmethod
    def _png_size(path: Path) -> tuple[int, int]:
        header = path.read_bytes()[:24]
        assert header[:8] == b"\x89PNG\r\n\x1a\n" and header[12:16] == b"IHDR"
        return struct.unpack(">II", header[16:24])

    def test_v3_brand_assets_and_markup(self) -> None:
        docs = Path(__file__).resolve().parent.parent / "docs"
        self.assertTrue((docs / "assets" / "logo.svg").exists())
        self.assertEqual(self._png_size(docs / "assets" / "icon-192.png"), (192, 192))
        self.assertEqual(self._png_size(docs / "assets" / "icon-512.png"), (512, 512))
        self.assertEqual(self._png_size(docs / "assets" / "og-card.png"), (1200, 630))
        manifest = json.loads((docs / "manifest.webmanifest").read_text(encoding="utf-8"))
        self.assertEqual(manifest["display"], "standalone")
        html = (docs / "index.html").read_text(encoding="utf-8")
        app_js = (docs / "app.js").read_text(encoding="utf-8")
        for token in (
            'href="manifest.webmanifest"', 'href="assets/logo.svg"', ">Hub</a>",
            'id="btn-toggle-filters"', 'id="filters-secondary"', 'id="btn-watchlist-filter"',
            'id="modal-watchlist-export"', 'id="drawer-prev"', 'id="drawer-next"',
            'id="drawer-note"', 'id="drawer-star-btn"', ">☀</button>",
        ):
            self.assertIn(token, html, f"Missing token: {token}")
        self.assertNotIn("☀️", html)
        self.assertNotIn("🌙", html)
        self.assertIn('? "☀" : "☾"', app_js)
        self.assertNotIn("☀️", app_js)
        self.assertNotIn("🌙", app_js)


if __name__ == "__main__":
    unittest.main()
