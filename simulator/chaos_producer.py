from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import polars as pl


def generate_fixtures(out_dir: str | Path = "artifacts") -> tuple[Path, Path]:
    base = Path(out_dir)
    base.mkdir(parents=True, exist_ok=True)

    now = datetime(2026, 12, 25, 8, 0, tzinfo=timezone.utc)
    healthy_rows = []
    for i in range(1, 51):
        healthy_rows.append(
            {
                "offset": i,
                "order_id": f"ORD-{1000 + i}",
                "event_ts": (now + timedelta(minutes=i)).isoformat(),
                "amount_cents": 15000 + (i * 250),
                "currency": "USD",
                "status": "PAID" if i % 7 != 0 else "PENDING",
            }
        )

    baseline_path = base / "baseline_orders.parquet"
    pl.DataFrame(healthy_rows).write_parquet(baseline_path)

    dlq_rows = [
        # Fingerprint 1: Unit drift (looks like dollars instead of cents)
        {"offset": 51, "order_id": "ORD-2001", "event_ts": now.isoformat(), "amount_cents": 120, "currency": "USD", "status": "PAID"},
        {"offset": 52, "order_id": "ORD-2002", "event_ts": now.isoformat(), "amount_cents": 250, "currency": "USD", "status": "PAID"},
        {"offset": 53, "order_id": "ORD-2003", "event_ts": now.isoformat(), "amount_cents": 180, "currency": "USD", "status": "PAID"},
        # Fingerprint 2: Duplicate order_id collision against baseline
        {"offset": 54, "order_id": "ORD-1005", "event_ts": now.isoformat(), "amount_cents": 999999, "currency": "USD", "status": "PAID"},
        {"offset": 55, "order_id": "ORD-1006", "event_ts": now.isoformat(), "amount_cents": 888888, "currency": "USD", "status": "PAID"},
        # Fingerprint 3: Missing / invalid status
        {"offset": 56, "order_id": "ORD-2006", "event_ts": now.isoformat(), "amount_cents": 22000, "currency": "USD", "status": None},
        {"offset": 57, "order_id": "ORD-2007", "event_ts": now.isoformat(), "amount_cents": 24000, "currency": "USD", "status": "UNKNOWN"},
        # Fingerprint 4: Poison pill (corrupt non-numeric amount)
        {"offset": 58, "order_id": "ORD-2008", "event_ts": now.isoformat(), "amount_cents": "CORRUPT_XYZ", "currency": "USD", "status": "PAID"},
    ]

    dlq_path = base / "dlq_orders.jsonl"
    with dlq_path.open("w", encoding="utf-8") as f:
        for row in dlq_rows:
            f.write(json.dumps(row) + "\n")

    return baseline_path, dlq_path


if __name__ == "__main__":
    baseline, dlq = generate_fixtures()
    print(f"Wrote baseline: {baseline}")
    print(f"Wrote DLQ stream: {dlq}")
