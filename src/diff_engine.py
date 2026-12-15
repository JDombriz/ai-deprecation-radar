"""Compute daily lifecycle diffs, changelog (with same-day merge), and KPI history."""

from __future__ import annotations

from datetime import date
from typing import Any


def compute_diff(
    previous_dataset: dict[str, Any] | None,
    current_dataset: dict[str, Any],
) -> dict[str, Any]:
    """Compare ``previous_dataset`` and ``current_dataset`` for deprecation changes."""
    summary = current_dataset["summary"]
    cur_date = summary["date"]
    updated_at = summary["updated_at"]

    if not previous_dataset or not previous_dataset.get("models"):
        return {
            "date": cur_date,
            "updated_at": updated_at,
            "is_baseline": True,
            "added": [],
            "removed": [],
            "date_changes": [],
            "newly_retired": [],
            "stats": {
                "added_count": 0,
                "removed_count": 0,
                "date_changes_count": 0,
                "newly_retired_count": 0,
            },
        }

    prev_map = {m["uid"]: m for m in previous_dataset["models"]}
    curr_map = {m["uid"]: m for m in current_dataset["models"]}

    added = [
        {
            "uid": curr_map[uid]["uid"],
            "id": curr_map[uid]["id"],
            "name": curr_map[uid]["name"],
            "provider": curr_map[uid]["provider"],
            "platform": curr_map[uid]["platform"],
            "shutdown_date": curr_map[uid]["shutdown_date"],
        }
        for uid in sorted(set(curr_map) - set(prev_map))
    ]

    removed = [
        {
            "uid": prev_map[uid]["uid"],
            "id": prev_map[uid]["id"],
            "name": prev_map[uid]["name"],
            "provider": prev_map[uid]["provider"],
            "platform": prev_map[uid]["platform"],
            "shutdown_date": prev_map[uid]["shutdown_date"],
        }
        for uid in sorted(set(prev_map) - set(curr_map))
    ]

    date_changes: list[dict[str, Any]] = []
    newly_retired: list[dict[str, Any]] = []

    for uid in sorted(set(curr_map) & set(prev_map)):
        old_m = prev_map[uid]
        new_m = curr_map[uid]

        old_shut = old_m.get("shutdown_date")
        new_shut = new_m.get("shutdown_date")
        if old_shut and new_shut and old_shut != new_shut:
            delta_days = (date.fromisoformat(new_shut) - date.fromisoformat(old_shut)).days
            date_changes.append(
                {
                    "uid": uid,
                    "id": new_m["id"],
                    "name": new_m["name"],
                    "provider": new_m["provider"],
                    "platform": new_m["platform"],
                    "old_shutdown_date": old_shut,
                    "new_shutdown_date": new_shut,
                    "delta_days": delta_days,
                    "direction": "accelerated" if delta_days < 0 else "extended",
                }
            )

        if old_m.get("urgency") != "retired" and new_m.get("urgency") == "retired":
            newly_retired.append(
                {
                    "uid": uid,
                    "id": new_m["id"],
                    "name": new_m["name"],
                    "provider": new_m["provider"],
                    "platform": new_m["platform"],
                    "shutdown_date": new_m["shutdown_date"],
                }
            )

    return {
        "date": cur_date,
        "updated_at": updated_at,
        "is_baseline": False,
        "added": added,
        "removed": removed,
        "date_changes": date_changes,
        "newly_retired": newly_retired,
        "stats": {
            "added_count": len(added),
            "removed_count": len(removed),
            "date_changes_count": len(date_changes),
            "newly_retired_count": len(newly_retired),
        },
    }


def _merge_same_day_diff(existing: dict[str, Any], incoming: dict[str, Any]) -> dict[str, Any]:
    """Merge a same-day rerun into ``existing`` without losing earlier events."""
    inc_added = incoming.get("added") or []
    inc_removed = incoming.get("removed") or []
    inc_changes = incoming.get("date_changes") or []
    inc_retired = incoming.get("newly_retired") or []
    has_incoming = bool(inc_added or inc_removed or inc_changes or inc_retired)

    if existing.get("is_baseline") and not has_incoming:
        return {**existing, "updated_at": incoming.get("updated_at", existing.get("updated_at"))}

    added_map = {m["uid"]: m for m in (existing.get("added") or []) if m.get("uid")}
    removed_map = {m["uid"]: m for m in (existing.get("removed") or []) if m.get("uid")}
    retired_map = {m["uid"]: m for m in (existing.get("newly_retired") or []) if m.get("uid")}

    for item in inc_added:
        uid = item.get("uid")
        if uid:
            added_map[uid] = item
            removed_map.pop(uid, None)

    for item in inc_removed:
        uid = item.get("uid")
        if uid:
            removed_map[uid] = item
            added_map.pop(uid, None)

    for item in inc_retired:
        uid = item.get("uid")
        if uid:
            retired_map[uid] = item

    changes_map = {c["uid"]: dict(c) for c in (existing.get("date_changes") or []) if c.get("uid")}
    for ch in inc_changes:
        uid = ch.get("uid")
        if not uid:
            continue
        if uid not in changes_map:
            changes_map[uid] = dict(ch)
            continue
        prev = changes_map[uid]
        old_shut = prev["old_shutdown_date"]
        new_shut = ch["new_shutdown_date"]
        if old_shut == new_shut:
            changes_map.pop(uid, None)
            continue
        delta_days = (date.fromisoformat(new_shut) - date.fromisoformat(old_shut)).days
        changes_map[uid] = {
            **prev,
            "new_shutdown_date": new_shut,
            "delta_days": delta_days,
            "direction": "accelerated" if delta_days < 0 else "extended",
        }

    added = [added_map[k] for k in sorted(added_map)]
    removed = [removed_map[k] for k in sorted(removed_map)]
    date_changes = [changes_map[k] for k in sorted(changes_map)]
    newly_retired = [retired_map[k] for k in sorted(retired_map)]

    return {
        "date": incoming["date"],
        "updated_at": incoming.get("updated_at", existing.get("updated_at")),
        "is_baseline": False,
        "added": added,
        "removed": removed,
        "date_changes": date_changes,
        "newly_retired": newly_retired,
        "stats": {
            "added_count": len(added),
            "removed_count": len(removed),
            "date_changes_count": len(date_changes),
            "newly_retired_count": len(newly_retired),
        },
    }


def update_changelog(
    existing_changelog: list[dict[str, Any]] | None,
    diff_entry: dict[str, Any],
    max_days: int = 90,
) -> list[dict[str, Any]]:
    """Upsert ``diff_entry`` by date, merging same-day reruns up to ``max_days``."""
    same_day = next((e for e in (existing_changelog or []) if e.get("date") == diff_entry["date"]), None)
    merged_entry = _merge_same_day_diff(same_day, diff_entry) if same_day is not None else diff_entry
    entries = [e for e in (existing_changelog or []) if e.get("date") != diff_entry["date"]]
    entries.insert(0, merged_entry)
    entries.sort(key=lambda e: e.get("date", ""), reverse=True)
    return entries[:max_days]


def update_history(
    existing_history: list[dict[str, Any]] | None,
    current_summary: dict[str, Any],
    max_days: int = 365,
) -> list[dict[str, Any]]:
    """Upsert daily KPI snapshot by date, sorted ascending up to ``max_days``."""
    snapshot = {
        "date": current_summary["date"],
        "total_tracked": current_summary["total_tracked"],
        "upcoming_count": current_summary["upcoming_count"],
        "retired_count": current_summary["retired_count"],
        "urgency_counts": current_summary["urgency_counts"],
        "platform_count": current_summary["platform_count"],
        "multi_cloud_families_count": current_summary["multi_cloud_families_count"],
    }
    entries = [e for e in (existing_history or []) if e.get("date") != snapshot["date"]]
    entries.append(snapshot)
    entries.sort(key=lambda e: e.get("date", ""))
    return entries[-max_days:]
