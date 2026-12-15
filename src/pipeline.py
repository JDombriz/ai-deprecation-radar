"""Main ETL entrypoint for AI Deprecation Radar."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.build_site import build_site_artifacts
from src.diff_engine import compute_diff, update_changelog, update_history
from src.fetch import fetch_litellm_catalog, fetch_models_dev, fetch_openrouter_models
from src.normalize import normalize_deprecations


def _load_json_if_exists(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return default


def run_pipeline(data_dir: Path = Path("data"), docs_dir: Path = Path("docs")) -> dict[str, Any]:
    """Execute fetch -> normalize -> diff -> build_site and return the normalized dataset."""
    litellm_catalog, litellm_ok = fetch_litellm_catalog()
    openrouter_models, openrouter_ok = fetch_openrouter_models()
    models_dev, models_dev_ok = fetch_models_dev()

    previous_latest = _load_json_if_exists(data_dir / "latest.json", None)
    existing_changelog = _load_json_if_exists(data_dir / "changelog.json", [])
    existing_history = _load_json_if_exists(data_dir / "history.json", [])

    current_latest = normalize_deprecations(
        litellm_catalog=litellm_catalog,
        openrouter_models=openrouter_models,
        models_dev=models_dev,
        sources_status={
            "litellm": litellm_ok,
            "openrouter": openrouter_ok,
            "models_dev": models_dev_ok,
        },
    )
    diff_entry = compute_diff(previous_latest, current_latest)
    changelog = update_changelog(existing_changelog, diff_entry)
    history = update_history(existing_history, current_latest["summary"])

    build_site_artifacts(
        latest=current_latest,
        changelog=changelog,
        history=history,
        data_dir=data_dir,
        docs_dir=docs_dir,
    )
    return current_latest


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the AI Deprecation Radar ETL pipeline.")
    parser.add_argument("--data-dir", type=Path, default=Path("data"), help="Output directory for data files.")
    parser.add_argument("--docs-dir", type=Path, default=Path("docs"), help="Output directory for GitHub Pages site.")
    args = parser.parse_args()

    dataset = run_pipeline(data_dir=args.data_dir, docs_dir=args.docs_dir)
    s = dataset["summary"]
    uc = s["urgency_counts"]
    print(
        f"Synced {s['total_tracked']} lifecycle entries across {s['platform_count']} platforms "
        f"(critical: {uc['critical']}, soon: {uc['soon']}, planned: {uc['planned']}, retired: {uc['retired']}, "
        f"multi-cloud families: {s['multi_cloud_families_count']})."
    )


if __name__ == "__main__":
    main()
