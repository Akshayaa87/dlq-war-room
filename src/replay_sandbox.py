from __future__ import annotations

from typing import Any

import polars as pl


def run_sandbox_replay(
    baseline_path: str,
    incident: dict[str, Any],
    contract: dict[str, Any],
    strategy: str,
) -> dict[str, Any]:
    pk = contract["primary_key"]
    allowed_statuses = set(contract["allowed_statuses"])
    min_amt = float(contract["amount_bounds_cents"]["min"])
    max_amt = float(contract["amount_bounds_cents"]["max"])

    baseline_df = pl.read_parquet(baseline_path)
    existing_ids = set(baseline_df[pk].to_list())

    samples = incident.get("sample_rows", [])
    failures: list[str] = []
    replayable: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []

    for row in samples:
        updated = dict(row)
        order_id = updated.get(pk)

        if order_id in existing_ids:
            failures.append(f"PK collision on {order_id}")
            quarantined.append({**updated, "quarantine_reason": "duplicate_primary_key"})
            continue

        raw_amt = updated.get("amount_cents")
        try:
            amt = float(raw_amt)
        except (TypeError, ValueError):
            failures.append(f"Non-numeric amount_cents on {order_id}: {raw_amt!r}")
            quarantined.append({**updated, "quarantine_reason": "poison_pill_type"})
            continue

        if strategy == "scale_cents_100x" and amt < min_amt:
            amt = amt * 100.0
            updated["amount_cents"] = int(amt)

        if strategy == "normalize_status" and updated.get("status") not in allowed_statuses:
            updated["status"] = "PENDING"

        if amt < min_amt or amt > max_amt:
            failures.append(f"Amount out of bounds on {order_id}: {amt}")
            quarantined.append({**updated, "quarantine_reason": "amount_bounds"})
            continue

        if updated.get("status") not in allowed_statuses:
            failures.append(f"Invalid status on {order_id}: {updated.get('status')!r}")
            quarantined.append({**updated, "quarantine_reason": "invalid_status"})
            continue

        replayable.append(updated)

    # Auto-healable clusters pass if they produced replayable rows with zero remaining failures.
    if incident.get("auto_healable_hint") and replayable and not failures:
        return {
            "passed": True,
            "failures": [],
            "replayable": replayable,
            "quarantined": quarantined,
        }

    return {
        "passed": False,
        "failures": failures or ["Cluster requires manual quarantine / escalation."],
        "replayable": replayable,
        "quarantined": quarantined or samples,
    }

