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

from src.build_site import build_rss_feed, build_site_artifacts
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

    def test_non_api_product_notices_separated_and_excluded_from_api_ranking(self) -> None:
        fixed_now = datetime(2026, 12, 22, 6, 30, tzinfo=timezone.utc)
        litellm = {
            "chatgpt/gpt-5.6-sol": {"litellm_provider": "chatgpt", "deprecation_date": "2026-12-23"},
            "chatgpt/gpt-5.6-terra": {"litellm_provider": "openai", "deprecation_date": "2026-12-23"},
            "github_copilot/claude-opus-4.8": {"litellm_provider": "github_copilot", "deprecation_date": "2026-12-14"},
            "mistral/codestral-2508": {"litellm_provider": "mistral", "deprecation_date": "2026-12-31"},
        }
        curated = {"official_docs": {}, "replacements": [], "curated_entries": []}
        res = normalize_deprecations(litellm_catalog=litellm, openrouter_models=[], models_dev={}, curated=curated, now=fixed_now)

        self.assertEqual(res["summary"]["total_tracked"], 1)
        self.assertEqual(res["summary"]["product_notices_count"], 3)
        self.assertEqual(res["summary"]["product_platform_counts"], {"ChatGPT App": 2, "GitHub Copilot": 1})
        self.assertEqual(res["summary"]["next_shutdown"]["id"], "mistral/codestral-2508")
        self.assertEqual(res["summary"]["next_direct_api_shutdown"]["id"], "mistral/codestral-2508")
        self.assertEqual([m["id"] for m in res["models"]], ["mistral/codestral-2508"])

        notices = {m["id"]: m for m in res["product_notices"]}
        self.assertEqual(notices["chatgpt/gpt-5.6-sol"]["platform"], "ChatGPT App")
        self.assertEqual(notices["chatgpt/gpt-5.6-terra"]["platform"], "ChatGPT App")
        self.assertEqual(notices["github_copilot/claude-opus-4.8"]["platform"], "GitHub Copilot")
        for m in notices.values():
            self.assertFalse(m["is_api"])
            self.assertEqual(m["surface"], "product")
            self.assertIn("product release notes", m["migration_note_en"].lower())

        rss = build_rss_feed(res, [])
        self.assertNotIn("chatgpt/gpt-5.6-sol", rss)
        self.assertNotIn("chatgpt/gpt-5.6-terra", rss)
        self.assertNotIn("github_copilot/claude-opus-4.8", rss)
        self.assertIn("mistral/codestral-2508", rss)

    def test_third_party_hosts_not_labeled_direct_api(self) -> None:
        fixed_now = datetime(2026, 12, 22, 6, 30, tzinfo=timezone.utc)
        litellm = {
            "dashscope/qwen-flash": {"litellm_provider": "dashscope", "deprecation_date": "2027-03-01"},
            "fal_ai/decart/lucy-restyle": {"litellm_provider": "fal_ai", "deprecation_date": "2026-12-27"},
            "fireworks_ai/deepseek-v4-pro": {"litellm_provider": "fireworks_ai", "deprecation_date": "2027-01-10"},
            "databricks/databricks-claude-sonnet-4-5": {"litellm_provider": "databricks", "deprecation_date": "2027-03-15"},
            "baseten/zai-org/GLM-5": {"litellm_provider": "baseten", "deprecation_date": "2027-01-15"},
            "wandb/deepseek-ai/DeepSeek-V3.1": {"litellm_provider": "wandb", "deprecation_date": "2027-01-20"},
            "crusoe/zai-org/GLM-5.3": {"litellm_provider": "crusoe", "deprecation_date": "2026-12-24"},
            "abliteration/abliterated-model-large": {"litellm_provider": "abliteration", "deprecation_date": "2026-12-24"},
            "low/gpt-image-1": {"litellm_provider": "openai", "deprecation_date": "2027-02-01"},
            "babbage-002": {"litellm_provider": "text-completion-openai", "deprecation_date": "2027-02-02"},
            "codestral/codestral-latest": {"litellm_provider": "codestral", "deprecation_date": "2026-12-31"},
            "bedrock_mantle/deepseek.v3.1": {"litellm_provider": "bedrock_mantle", "deprecation_date": "2027-03-30"},
            "anthropic_google_cloud/claude-opus-4-5": {"litellm_provider": "anthropic_google_cloud", "deprecation_date": "2027-01-22"},
        }
        curated = {"official_docs": {}, "replacements": [], "curated_entries": []}
        res = normalize_deprecations(litellm_catalog=litellm, openrouter_models=[], models_dev={}, curated=curated, now=fixed_now)
        by_id = {m["id"]: m for m in res["models"]}

        for third_party_id in (
            "dashscope/qwen-flash",
            "fal_ai/decart/lucy-restyle",
            "fireworks_ai/deepseek-v4-pro",
            "databricks/databricks-claude-sonnet-4-5",
            "baseten/zai-org/GLM-5",
            "wandb/deepseek-ai/DeepSeek-V3.1",
            "crusoe/zai-org/GLM-5.3",
            "abliteration/abliterated-model-large",
        ):
            self.assertNotEqual(by_id[third_party_id]["platform"], "Direct API", third_party_id)
            self.assertEqual(by_id[third_party_id]["surface"], "api")
            self.assertTrue(by_id[third_party_id]["is_api"])

        self.assertEqual(by_id["abliteration/abliterated-model-large"]["platform"], "Hosted / 3rd-Party")
        self.assertEqual(by_id["bedrock_mantle/deepseek.v3.1"]["platform"], "AWS Bedrock")
        self.assertEqual(by_id["anthropic_google_cloud/claude-opus-4-5"]["platform"], "Vertex AI")

        for direct_id in ("low/gpt-image-1", "babbage-002", "codestral/codestral-latest"):
            self.assertEqual(by_id[direct_id]["platform"], "Direct API", direct_id)

        self.assertEqual(res["summary"]["next_direct_api_shutdown"]["id"], "codestral/codestral-latest")

    def test_filters_image_dim_duplicates_tilde_aliases_fixes_docs_and_prioritizes_primary_next_shutdown(self) -> None:
        fixed_now = datetime(2026, 12, 23, 6, 30, tzinfo=timezone.utc)
        litellm = {
            "high/1024-x-1024/gpt-image-1.5": {"litellm_provider": "openai", "deprecation_date": "2026-12-01"},
            "1024-x-1024/gpt-image-1.5": {"litellm_provider": "openai", "deprecation_date": "2026-12-01"},
            "gpt-image-1.5": {"litellm_provider": "openai", "deprecation_date": "2026-12-01"},
            "abliteration/abliterated-model-large": {"litellm_provider": "abliteration", "deprecation_date": "2026-12-24"},
            "mistral/codestral-2508": {"litellm_provider": "mistral", "deprecation_date": "2026-12-31"},
        }
        openrouter = [
            {"id": "~z-ai/glm-latest:free", "name": "GLM Latest", "expiration_date": "2026-12-25"},
            {"id": "thinkingmachines/inkling-small", "name": "Inkling Small", "expiration_date": "2026-12-26"},
        ]
        curated = {
            "official_docs": {
                "mistralai": "https://docs.mistral.ai/getting-started/models/models_overview/",
                "hosted": "https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json",
                "openrouter": "https://openrouter.ai/models",
            },
            "replacements": [],
            "curated_entries": [],
        }
        res = normalize_deprecations(litellm_catalog=litellm, openrouter_models=openrouter, models_dev={}, curated=curated, now=fixed_now)
        by_id = {m["id"]: m for m in res["models"]}

        self.assertNotIn("high/1024-x-1024/gpt-image-1.5", by_id)
        self.assertNotIn("1024-x-1024/gpt-image-1.5", by_id)
        self.assertNotIn("~z-ai/glm-latest:free", by_id)
        self.assertIn("gpt-image-1.5", by_id)
        self.assertIn("docs.mistral.ai", by_id["mistral/codestral-2508"]["official_docs_url"])
        self.assertNotIn("openrouter.ai", by_id["abliteration/abliterated-model-large"]["official_docs_url"])
        self.assertEqual(res["summary"]["next_shutdown"]["id"], "thinkingmachines/inkling-small")
        self.assertEqual(res["summary"]["next_direct_api_shutdown"]["id"], "mistral/codestral-2508")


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

    def test_diff_ignores_platform_reclassification_and_product_split(self) -> None:
        prev = {
            "summary": {"date": "2026-12-22", "updated_at": "2026-12-22T14:29:11Z"},
            "models": [
                {
                    "uid": "direct::dashscope/qwen-flash",
                    "id": "dashscope/qwen-flash",
                    "name": "dashscope/qwen-flash",
                    "provider": "Qwen",
                    "platform": "Direct API",
                    "shutdown_date": "2027-03-01",
                    "urgency": "soon",
                },
                {
                    "uid": "direct::chatgpt/gpt-5.6-sol",
                    "id": "chatgpt/gpt-5.6-sol",
                    "name": "chatgpt/gpt-5.6-sol",
                    "provider": "OpenAI",
                    "platform": "Direct API",
                    "shutdown_date": "2026-12-23",
                    "urgency": "critical",
                },
            ],
        }
        curr = {
            "summary": {"date": "2026-12-23", "updated_at": "2026-12-23T06:30:00Z"},
            "models": [
                {
                    "uid": "dashscope::dashscope/qwen-flash",
                    "id": "dashscope/qwen-flash",
                    "name": "dashscope/qwen-flash",
                    "provider": "Qwen",
                    "platform": "Alibaba DashScope",
                    "shutdown_date": "2027-03-01",
                    "urgency": "soon",
                },
            ],
            "product_notices": [
                {
                    "uid": "chatgpt::chatgpt/gpt-5.6-sol",
                    "id": "chatgpt/gpt-5.6-sol",
                    "name": "chatgpt/gpt-5.6-sol",
                    "provider": "OpenAI",
                    "platform": "ChatGPT App",
                    "shutdown_date": "2026-12-23",
                    "urgency": "critical",
                    "is_api": False,
                }
            ],
        }
        diff = compute_diff(prev, curr)
        self.assertEqual(diff["added"], [])
        self.assertEqual(diff["removed"], [])
        self.assertEqual(diff["date_changes"], [])
        self.assertEqual(diff["newly_retired"], [])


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
