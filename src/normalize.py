"""Normalize multi-source AI model deprecation & lifecycle data."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

PRICING_RADAR_URL = "https://jdombriz.github.io/llm-pricing-radar/"

PROVIDER_NAMES: dict[str, str] = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "google": "Google",
    "gemini": "Google",
    "deepseek": "DeepSeek",
    "meta-llama": "Meta",
    "meta": "Meta",
    "mistralai": "Mistral",
    "mistral": "Mistral",
    "x-ai": "xAI",
    "xai": "xAI",
    "qwen": "Qwen",
    "cohere": "Cohere",
    "cohere_chat": "Cohere",
    "amazon": "Amazon",
    "microsoft": "Microsoft",
    "nvidia": "NVIDIA",
    "perplexity": "Perplexity",
    "minimax": "MiniMax",
    "z-ai": "Z.ai",
    "moonshotai": "Moonshot",
    "moonshot": "Moonshot",
    "soniox": "Soniox",
    "sarvam": "Sarvam",
    "upstage": "Upstage",
}

NON_API_PLATFORMS: dict[str, tuple[str, str]] = {
    "chatgpt": ("ChatGPT App", "chatgpt"),
    "github_copilot": ("GitHub Copilot", "github_copilot"),
}
NON_API_PLATFORM_SLUGS: set[str] = {slug for _label, slug in NON_API_PLATFORMS.values()}

PLATFORM_MAP: dict[str, tuple[str, str]] = {
    "bedrock": ("AWS Bedrock", "bedrock"),
    "bedrock_converse": ("AWS Bedrock", "bedrock"),
    "bedrock_mantle": ("AWS Bedrock", "bedrock"),
    "azure": ("Azure OpenAI", "azure"),
    "azure_ai": ("Azure AI", "azure"),
    "vertex_ai": ("Vertex AI", "vertex"),
    "vertex_ai-language-models": ("Vertex AI", "vertex"),
    "vertex_ai-vision-models": ("Vertex AI", "vertex"),
    "vertex_ai-anthropic_models": ("Vertex AI", "vertex"),
    "vertex_ai-llama_models": ("Vertex AI", "vertex"),
    "vertex_ai-mistral_models": ("Vertex AI", "vertex"),
    "anthropic_google_cloud": ("Vertex AI", "vertex"),
    "openrouter": ("OpenRouter", "openrouter"),
    "together_ai": ("Together AI", "together"),
    "groq": ("Groq", "groq"),
    "dashscope": ("Alibaba DashScope", "dashscope"),
    "databricks": ("Databricks", "databricks"),
    "fireworks_ai": ("Fireworks AI", "fireworks_ai"),
    "fal_ai": ("fal.ai", "fal_ai"),
    "baseten": ("Baseten", "baseten"),
    "wandb": ("W&B Inference", "wandb"),
    "crusoe": ("Crusoe Cloud", "crusoe"),
    "cerebras": ("Cerebras", "cerebras"),
    "friendliai": ("FriendliAI", "friendliai"),
    "huawei_maas": ("Huawei MaaS", "huawei_maas"),
    "scaleway": ("Scaleway", "scaleway"),
    "openai": ("Direct API", "direct"),
    "text-completion-openai": ("Direct API", "direct"),
    "anthropic": ("Direct API", "direct"),
    "gemini": ("Direct API", "direct"),
    "mistral": ("Direct API", "direct"),
    "codestral": ("Direct API", "direct"),
    "text-completion-codestral": ("Direct API", "direct"),
    "deepseek": ("Direct API", "direct"),
    "cohere": ("Direct API", "direct"),
    "cohere_chat": ("Direct API", "direct"),
    "xai": ("Direct API", "direct"),
    "moonshot": ("Direct API", "direct"),
    "meta": ("Direct API", "direct"),
    "soniox": ("Direct API", "direct"),
    "sarvam": ("Direct API", "direct"),
}

_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
_VERSION_SUFFIX_RE = re.compile(r"(-v\d+:\d+|:\d+|@default)$")
_IMAGE_DIM_KEY_RE = re.compile(r"^(?:(?:low|medium|high|standard|hd)/)?\d+-x-\d+/")
PRIMARY_API_PLATFORM_SLUGS: set[str] = {"direct", "bedrock", "azure", "vertex", "openrouter"}


def load_curated_migrations(path: Path | None = None) -> dict[str, Any]:
    """Load curated official docs, replacement rules, and reference entries."""
    target = path or (Path(__file__).resolve().parent / "curated_migrations.json")
    if not target.exists():
        return {"official_docs": {}, "replacements": [], "curated_entries": []}
    return json.loads(target.read_text(encoding="utf-8"))


def parse_iso_date(value: Any) -> date | None:
    """Parse an ISO YYYY-MM-DD date string safely."""
    if not value:
        return None
    match = _DATE_RE.search(str(value).strip())
    if not match:
        return None
    try:
        return date.fromisoformat(match.group(1))
    except ValueError:
        return None


def classify_urgency(days_remaining: int) -> str:
    """Classify lifecycle urgency from days remaining until shutdown."""
    if days_remaining < 0:
        return "retired"
    if days_remaining <= 30:
        return "critical"
    if days_remaining <= 90:
        return "soon"
    return "planned"


def _format_provider(slug: str) -> str:
    key = slug.strip().lower()
    if key in PROVIDER_NAMES:
        return PROVIDER_NAMES[key]
    return key.replace("-", " ").replace("_", " ").title() or "Other"


def _detect_platform(model_id: str, litellm_provider: str = "") -> tuple[str, str]:
    lp = litellm_provider.strip().lower()
    prefix = model_id.split("/", 1)[0].strip().lower() if "/" in model_id else ""
    if prefix in NON_API_PLATFORMS:
        return NON_API_PLATFORMS[prefix]
    if lp in NON_API_PLATFORMS:
        return NON_API_PLATFORMS[lp]
    if lp in PLATFORM_MAP:
        return PLATFORM_MAP[lp]
    if prefix in PLATFORM_MAP:
        return PLATFORM_MAP[prefix]
    if "bedrock" in lp or model_id.startswith("bedrock"):
        return ("AWS Bedrock", "bedrock")
    if "azure" in lp or model_id.startswith("azure"):
        return ("Azure OpenAI", "azure")
    if "vertex" in lp or "google_cloud" in lp or model_id.startswith("vertex_ai/"):
        return ("Vertex AI", "vertex")
    if lp or "/" in model_id:
        return ("Hosted / 3rd-Party", "hosted")
    return ("Direct API", "direct")


def _detect_provider_slug(model_id: str, litellm_provider: str = "") -> str:
    low_id = model_id.lower()
    for token, slug in (
        ("anthropic", "anthropic"),
        ("claude", "anthropic"),
        ("openai", "openai"),
        ("gpt-", "openai"),
        ("o1", "openai"),
        ("o3", "openai"),
        ("o4", "openai"),
        ("gemini", "google"),
        ("google", "google"),
        ("gemma", "google"),
        ("mistral", "mistralai"),
        ("codestral", "mistralai"),
        ("devstral", "mistralai"),
        ("deepseek", "deepseek"),
        ("qwen", "qwen"),
        ("llama", "meta-llama"),
        ("meta.", "meta-llama"),
        ("cohere", "cohere"),
        ("command-", "cohere"),
        ("grok", "x-ai"),
    ):
        if token in low_id:
            return slug
    lp = litellm_provider.strip().lower()
    if lp in PROVIDER_NAMES:
        return lp
    if "/" in model_id:
        return model_id.split("/", 1)[0].strip().lower()
    return "other"


def extract_canonical_family(model_id: str) -> str:
    """Normalize a provider/cloud-prefixed model ID into a cross-cloud canonical family."""
    s = model_id.strip().lower()
    # Remove cloud/routing prefixes repeatedly
    for prefix in (
        "bedrock/anthropic.",
        "bedrock/meta.",
        "bedrock/amazon.",
        "bedrock/cohere.",
        "bedrock/mistral.",
        "bedrock/",
        "azure_ai/",
        "azure/",
        "vertex_ai/",
        "together_ai/",
        "openrouter/",
        "groq/",
        "openai/",
        "anthropic/",
        "google/",
        "gemini/",
        "deepseek/",
        "mistralai/",
        "mistral/",
        "cohere/",
        "cohere_chat/",
        "qwen/",
        "x-ai/",
        "xai/",
        "meta-llama/",
    ):
        if s.startswith(prefix):
            s = s[len(prefix) :]
    # Strip trailing :free / :beta / :v1:0 / @date variants
    s = _VERSION_SUFFIX_RE.sub("", s)
    s = s.split(":", 1)[0]
    s = s.replace("@", "-")
    return s.strip()


def _match_replacement(
    canonical_family: str,
    model_id: str,
    curated: dict[str, Any],
) -> tuple[str, str, str]:
    haystack = f"{canonical_family} {model_id}".lower()
    for rule in curated.get("replacements") or []:
        pattern = str(rule.get("pattern") or "").lower()
        if pattern and pattern in haystack:
            return (
                str(rule.get("replacement") or ""),
                str(rule.get("note_en") or ""),
                str(rule.get("note_es") or ""),
            )
    return (
        "Check provider docs for current GA successor",
        "Verify active successor model and API compatibility in provider documentation.",
        "Verifica el modelo sucesor activo y la compatibilidad en la documentación del proveedor.",
    )


def _official_docs_url(provider_slug: str, platform_slug: str, curated: dict[str, Any]) -> str:
    docs = curated.get("official_docs") or {}
    if platform_slug in docs:
        return str(docs[platform_slug])
    if provider_slug in docs:
        return str(docs[provider_slug])
    if platform_slug == "openrouter":
        return str(docs.get("openrouter") or "https://openrouter.ai/models")
    return str(
        docs.get("hosted")
        or "https://github.com/BerriAI/litellm/blob/main/model_prices_and_context_window.json"
    )


def _index_models_dev(models_dev: dict[str, Any] | None) -> dict[str, dict[str, Any]]:
    index: dict[str, dict[str, Any]] = {}
    if not isinstance(models_dev, dict):
        return index
    for _prov_key, prov_val in models_dev.items():
        if not isinstance(prov_val, dict):
            continue
        models_map = prov_val.get("models")
        if not isinstance(models_map, dict):
            continue
        for mid, mdata in models_map.items():
            if isinstance(mdata, dict):
                index[extract_canonical_family(str(mid))] = mdata
    return index


def _build_multi_cloud_groups(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_family: dict[str, list[dict[str, Any]]] = {}
    for m in models:
        fam = m["canonical_family"]
        if fam:
            by_family.setdefault(fam, []).append(m)

    groups: list[dict[str, Any]] = []
    for fam, items in by_family.items():
        distinct_platforms = {it["platform"] for it in items}
        if len(distinct_platforms) < 2:
            continue
        # Keep earliest entry per platform for clean comparison
        per_platform: dict[str, dict[str, Any]] = {}
        for it in sorted(items, key=lambda x: x["days_remaining"]):
            per_platform.setdefault(it["platform"], it)

        plat_list = sorted(per_platform.values(), key=lambda x: x["days_remaining"])
        min_d = plat_list[0]["days_remaining"]
        max_d = plat_list[-1]["days_remaining"]
        groups.append(
            {
                "canonical_family": fam,
                "provider": plat_list[0]["provider"],
                "replacement_model": plat_list[0]["replacement_model"],
                "min_days_remaining": min_d,
                "max_days_remaining": max_d,
                "spread_days": max_d - min_d,
                "platforms": [
                    {
                        "uid": p["uid"],
                        "platform": p["platform"],
                        "platform_slug": p["platform_slug"],
                        "shutdown_date": p["shutdown_date"],
                        "days_remaining": p["days_remaining"],
                        "urgency": p["urgency"],
                    }
                    for p in plat_list
                ],
            }
        )

    groups.sort(key=lambda g: (g["min_days_remaining"], -g["spread_days"], g["canonical_family"]))
    return groups


def normalize_deprecations(
    litellm_catalog: dict[str, dict[str, Any]] | None = None,
    openrouter_models: list[dict[str, Any]] | None = None,
    models_dev: dict[str, Any] | None = None,
    curated: dict[str, Any] | None = None,
    now: datetime | None = None,
    sources_status: dict[str, bool] | None = None,
) -> dict[str, Any]:
    """Normalize multi-source deprecation dates into the unified ``latest.json`` schema."""
    now_dt = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    today = now_dt.date()
    curated_map = curated if curated is not None else load_curated_migrations()
    md_index = _index_models_dev(models_dev)

    merged: dict[str, dict[str, Any]] = {}

    def _upsert_record(
        *,
        model_id: str,
        name: str,
        provider_slug: str,
        platform: str,
        platform_slug: str,
        deprecation_date: date | None,
        shutdown_date: date,
        source_label: str,
        mode: str = "chat",
        replacement_override: str | None = None,
        note_en_override: str | None = None,
        note_es_override: str | None = None,
        docs_url_override: str | None = None,
        context_length: int = 0,
    ) -> None:
        uid = f"{platform_slug}::{model_id}"
        canonical = extract_canonical_family(model_id)
        days_rem = (shutdown_date - today).days
        urgency = classify_urgency(days_rem)
        status = "retired" if days_rem < 0 else "deprecated"
        repl, note_en, note_es = _match_replacement(canonical, model_id, curated_map)

        md_entry = md_index.get(canonical) or {}
        if not context_length and isinstance(md_entry.get("limit"), dict):
            context_length = int(md_entry["limit"].get("context") or 0)

        existing = merged.get(uid)
        if existing:
            if source_label not in existing["sources"]:
                existing["sources"].append(source_label)
            if replacement_override:
                existing["replacement_model"] = replacement_override
            if note_en_override:
                existing["migration_note_en"] = note_en_override
            if note_es_override:
                existing["migration_note_es"] = note_es_override
            if docs_url_override:
                existing["official_docs_url"] = docs_url_override
            if deprecation_date and not existing["deprecation_date"]:
                existing["deprecation_date"] = deprecation_date.isoformat()
            # Curated official shutdown_date takes precedence when present
            if source_label == "Curated Official":
                existing["shutdown_date"] = shutdown_date.isoformat()
                existing["days_remaining"] = days_rem
                existing["urgency"] = urgency
                existing["status"] = status
            return

        is_api = platform_slug not in NON_API_PLATFORM_SLUGS
        surface = "api" if is_api else "product"
        if not is_api and not replacement_override and repl == "Check provider docs for current GA successor":
            repl = "Check product release notes for active models"
        if not is_api and not note_en_override and note_en == "Verify active successor model and API compatibility in provider documentation.":
            note_en = "Consumer/app product notice — does not set an API shutdown date. Verify active models in product release notes."
        if not is_api and not note_es_override and note_es == "Verifica el modelo sucesor activo y la compatibilidad en la documentación del proveedor.":
            note_es = "Aviso de producto/app — no fija fecha de cierre para la API. Verifica los modelos activos en las notas de versión del producto."

        merged[uid] = {
            "uid": uid,
            "id": model_id,
            "name": name,
            "canonical_family": canonical,
            "provider": _format_provider(provider_slug),
            "provider_slug": provider_slug,
            "platform": platform,
            "platform_slug": platform_slug,
            "surface": surface,
            "is_api": is_api,
            "mode": mode or "chat",
            "context_length": context_length,
            "deprecation_date": deprecation_date.isoformat() if deprecation_date else None,
            "shutdown_date": shutdown_date.isoformat(),
            "days_remaining": days_rem,
            "urgency": urgency,
            "status": status,
            "replacement_model": replacement_override or repl,
            "migration_note_en": note_en_override or note_en,
            "migration_note_es": note_es_override or note_es,
            "official_docs_url": docs_url_override or _official_docs_url(provider_slug, platform_slug, curated_map),
            "pricing_radar_url": PRICING_RADAR_URL,
            "sources": [source_label],
            "multi_cloud": False,
        }

    # 1. LiteLLM catalog
    for raw_id, info in (litellm_catalog or {}).items():
        if raw_id == "sample_spec" or not isinstance(info, dict):
            continue
        if _IMAGE_DIM_KEY_RE.match(raw_id):
            continue
        dep_dt = parse_iso_date(info.get("deprecation_date"))
        if not dep_dt:
            continue
        lp = str(info.get("litellm_provider") or "")
        platform, platform_slug = _detect_platform(raw_id, lp)
        prov_slug = _detect_provider_slug(raw_id, lp)
        ctx = int(info.get("max_input_tokens") or info.get("max_tokens") or 0)
        mode = str(info.get("mode") or "chat")
        _upsert_record(
            model_id=raw_id,
            name=raw_id,
            provider_slug=prov_slug,
            platform=platform,
            platform_slug=platform_slug,
            deprecation_date=None,
            shutdown_date=dep_dt,
            source_label="LiteLLM",
            mode=mode,
            context_length=ctx,
        )

    # 2. OpenRouter models (expiration_date / expirationDate)
    for raw in openrouter_models or []:
        if not isinstance(raw, dict):
            continue
        mid = str(raw.get("id") or "").strip()
        if not mid or mid.startswith("~"):
            continue
        exp_dt = parse_iso_date(raw.get("expiration_date") or raw.get("expirationDate"))
        if not exp_dt:
            continue
        prov_slug = _detect_provider_slug(mid)
        _upsert_record(
            model_id=mid,
            name=str(raw.get("name") or mid).strip(),
            provider_slug=prov_slug,
            platform="OpenRouter",
            platform_slug="openrouter",
            deprecation_date=None,
            shutdown_date=exp_dt,
            source_label="OpenRouter",
            context_length=int(raw.get("context_length") or 0),
        )

    # 3. Curated official entries (override / complement)
    for entry in curated_map.get("curated_entries") or []:
        shut_dt = parse_iso_date(entry.get("shutdown_date"))
        if not shut_dt:
            continue
        dep_dt = parse_iso_date(entry.get("deprecation_date"))
        _upsert_record(
            model_id=str(entry["model_id"] if "model_id" in entry else entry["id"]),
            name=str(entry.get("name") or entry.get("id")),
            provider_slug=str(entry.get("provider_slug") or "other"),
            platform=str(entry.get("platform") or "Direct API"),
            platform_slug=str(entry.get("platform_slug") or "direct"),
            deprecation_date=dep_dt,
            shutdown_date=shut_dt,
            source_label="Curated Official",
            replacement_override=entry.get("replacement_model"),
            note_en_override=entry.get("note_en"),
            note_es_override=entry.get("note_es"),
            docs_url_override=entry.get("official_docs_url"),
        )

    all_records = list(merged.values())
    models = [m for m in all_records if m["is_api"]]
    product_notices = [m for m in all_records if not m["is_api"]]

    multi_cloud_groups = _build_multi_cloud_groups(models)
    multi_families = {g["canonical_family"] for g in multi_cloud_groups}
    for m in models:
        m["multi_cloud"] = m["canonical_family"] in multi_families

    # Sort: upcoming soonest first (days_remaining >= 0 ascending), then retired most recently first
    sort_key = lambda m: (
        1 if m["days_remaining"] < 0 else 0,
        m["days_remaining"] if m["days_remaining"] >= 0 else -m["days_remaining"],
        m["provider"],
        m["id"],
    )
    models.sort(key=sort_key)
    product_notices.sort(key=sort_key)

    urgency_counts = {"critical": 0, "soon": 0, "planned": 0, "retired": 0}
    platform_counts: dict[str, int] = {}
    providers: set[str] = set()
    for m in models:
        urgency_counts[m["urgency"]] = urgency_counts.get(m["urgency"], 0) + 1
        platform_counts[m["platform"]] = platform_counts.get(m["platform"], 0) + 1
        providers.add(m["provider"])

    product_platform_counts: dict[str, int] = {}
    for m in product_notices:
        product_platform_counts[m["platform"]] = product_platform_counts.get(m["platform"], 0) + 1

    upcoming = [m for m in models if m["days_remaining"] >= 0]
    primary_upcoming = [m for m in upcoming if m["platform_slug"] in PRIMARY_API_PLATFORM_SLUGS]
    next_shut = primary_upcoming[0] if primary_upcoming else (upcoming[0] if upcoming else None)
    direct_upcoming = [m for m in upcoming if m["platform_slug"] == "direct"]
    next_direct_shut = direct_upcoming[0] if direct_upcoming else None

    def _shutdown_ref(entry: dict[str, Any] | None) -> dict[str, Any] | None:
        if not entry:
            return None
        return {
            "uid": entry["uid"],
            "id": entry["id"],
            "name": entry["name"],
            "provider": entry["provider"],
            "platform": entry["platform"],
            "shutdown_date": entry["shutdown_date"],
            "days_remaining": entry["days_remaining"],
        }

    summary = {
        "updated_at": now_dt.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "date": now_dt.strftime("%Y-%m-%d"),
        "total_tracked": len(models),
        "upcoming_count": len(upcoming),
        "retired_count": urgency_counts["retired"],
        "urgency_counts": urgency_counts,
        "provider_count": len(providers),
        "platform_count": len(platform_counts),
        "platform_counts": dict(sorted(platform_counts.items())),
        "product_notices_count": len(product_notices),
        "product_platform_counts": dict(sorted(product_platform_counts.items())),
        "multi_cloud_families_count": len(multi_cloud_groups),
        "next_shutdown": _shutdown_ref(next_shut),
        "next_direct_api_shutdown": _shutdown_ref(next_direct_shut),
        "sources_status": sources_status or {"litellm": True, "openrouter": True, "models_dev": True},
    }

    return {
        "summary": summary,
        "multi_cloud_groups": multi_cloud_groups,
        "models": models,
        "product_notices": product_notices,
    }
