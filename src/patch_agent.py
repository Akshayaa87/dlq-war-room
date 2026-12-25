from __future__ import annotations

import os
from typing import Any

import httpx


def draft_patch(
    incident: dict[str, Any],
    previous_failures: list[str],
    retry_count: int,
) -> tuple[str, str]:
    failure_type = incident.get("failure_type", "unknown")

    if failure_type == "amount_unit_drift":
        strategy = "scale_cents_100x"
        default_code = (
            'df.with_columns(\n'
            '    pl.when(pl.col("amount_cents") < 100)\n'
            '      .then(pl.col("amount_cents") * 100)\n'
            '      .otherwise(pl.col("amount_cents"))\n'
            '      .alias("amount_cents")\n'
            ')'
        )
    elif failure_type == "invalid_or_null_status":
        strategy = "normalize_status"
        default_code = (
            'df.with_columns(\n'
            '    pl.when(pl.col("status").is_in(["PAID", "PENDING", "REFUNDED"]))\n'
            '      .then(pl.col("status"))\n'
            '      .otherwise(pl.lit("PENDING"))\n'
            '      .alias("status")\n'
            ')'
        )
    else:
        strategy = "quarantine_only"
        default_code = "# Do not mutate; route offsets to manual review and key-dedup queue."

    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    model = os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free").strip()
    if not api_key or api_key == "your_openrouter_free_key_here":
        return strategy, default_code

    prompt = (
        f"Incident: {incident.get('fingerprint')} ({failure_type}). "
        f"Retry: {retry_count}. Previous sandbox failures: {previous_failures}. "
        f"Sample rows: {incident.get('sample_rows', [])[:2]}. "
        "Return a concise Polars transformation snippet in plain engineering terms."
    )
    try:
        resp = httpx.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 250,
            },
            timeout=15.0,
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"].strip()
        return strategy, content or default_code
    except Exception:
        return strategy, default_code

