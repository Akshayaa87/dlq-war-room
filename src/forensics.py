from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import polars as pl
import yaml


@dataclass
class IncidentCluster:
    fingerprint: str
    failure_type: str
    offsets: list[int]
    sample_rows: list[dict[str, Any]] = field(default_factory=list)
    auto_healable_hint: bool = True


def load_contract(contract_path: str | Path = "config/contracts.yaml") -> dict[str, Any]:
    with Path(contract_path).open("r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def analyze_dlq(
    baseline_parquet: str | Path,
    dlq_jsonl: str | Path,
    contract_path: str | Path = "config/contracts.yaml",
) -> list[IncidentCluster]:
    contract = load_contract(contract_path)
    pk = contract["primary_key"]
    min_amt = contract["amount_bounds_cents"]["min"]
    max_amt = contract["amount_bounds_cents"]["max"]
    allowed_statuses = set(contract["allowed_statuses"])

    baseline_df = pl.read_parquet(baseline_parquet)
    known_ids = set(baseline_df[pk].to_list())

    raw_rows: list[dict[str, Any]] = []
    with Path(dlq_jsonl).open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                raw_rows.append(json.loads(line))

    if not raw_rows:
        return []

    clusters: dict[str, IncidentCluster] = {}

    def record_issue(fingerprint: str, failure_type: str, row: dict[str, Any], healable: bool) -> None:
        if fingerprint not in clusters:
            clusters[fingerprint] = IncidentCluster(
                fingerprint=fingerprint,
                failure_type=failure_type,
                offsets=[],
                sample_rows=[],
                auto_healable_hint=healable,
            )
        cluster = clusters[fingerprint]
        if "offset" in row:
            cluster.offsets.append(int(row["offset"]))
        if len(cluster.sample_rows) < 3:
            cluster.sample_rows.append(row)

    for row in raw_rows:
        order_id = row.get(pk)
        status = row.get("status")
        raw_amount = row.get("amount_cents")

        if order_id in known_ids:
            record_issue("FP_DUP_PK", "duplicate_primary_key", row, healable=False)
            continue

        try:
            amount_val = float(raw_amount)
        except (TypeError, ValueError):
            record_issue("FP_POISON_AMOUNT", "poison_pill_type", row, healable=False)
            continue

        if amount_val < min_amt or amount_val > max_amt:
            record_issue("FP_UNIT_DRIFT", "amount_unit_drift", row, healable=True)
            continue

        if status not in allowed_statuses:
            record_issue("FP_BAD_STATUS", "invalid_or_null_status", row, healable=True)
            continue

    return list(clusters.values())
