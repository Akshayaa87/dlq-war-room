from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def publish_incident_artifacts(
    incident: dict[str, Any],
    strategy: str,
    patch_code: str,
    sandbox_result: dict[str, Any],
    retries_used: int,
    out_dir: str | Path = "artifacts",
) -> dict[str, str]:
    base = Path(out_dir)
    base.mkdir(parents=True, exist_ok=True)
    fp = incident["fingerprint"].lower()
    ts = datetime.now(timezone.utc).isoformat()

    manifest_path = base / f"{fp}_replay_manifest.json"
    replayable_offsets = [r["offset"] for r in sandbox_result.get("replayable", []) if "offset" in r]
    quarantined_offsets = [r["offset"] for r in sandbox_result.get("quarantined", []) if "offset" in r]

    manifest = {
        "generated_at_utc": ts,
        "fingerprint": incident["fingerprint"],
        "failure_type": incident["failure_type"],
        "strategy": strategy,
        "retries_used": retries_used,
        "sandbox_passed": sandbox_result.get("passed", False),
        "safe_to_replay_offsets": replayable_offsets,
        "quarantine_offsets": quarantined_offsets,
        "failures": sandbox_result.get("failures", []),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    rollback_path = base / f"{fp}_rollback.sql"
    ids_sql = ", ".join(
        f"'{r['order_id']}'" for r in sandbox_result.get("replayable", []) if r.get("order_id")
    ) or "'NONE'"
    rollback_sql = (
        f"-- Rollback template for {incident['fingerprint']} ({incident['failure_type']})\n"
        f"-- Review before executing against production orders.\n"
        f"DELETE FROM orders WHERE order_id IN ({ids_sql});\n"
    )
    rollback_path.write_text(rollback_sql, encoding="utf-8")

    dossier_path = base / f"{fp}_dossier.md"
    status_label = "AUTO_HEALABLE_READY" if sandbox_result.get("passed") else "QUARANTINE_MANUAL"
    dossier = (
        f"# Incident Dossier: {incident['fingerprint']}\n\n"
        f"- **Status:** `{status_label}`\n"
        f"- **Failure Type:** `{incident['failure_type']}`\n"
        f"- **Strategy:** `{strategy}`\n"
        f"- **Retries Used:** `{retries_used}`\n"
        f"- **Replayable Offsets:** `{replayable_offsets}`\n"
        f"- **Quarantined Offsets:** `{quarantined_offsets}`\n\n"
        f"## Plain-English Summary\n"
        f"The war room grouped failing stream records into `{incident['fingerprint']}` and tested a fix "
        f"on a copy of the data before touching live tables.\n\n"
        f"## Proposed Polars Patch / Action\n"
        f"```python\n{patch_code}\n```\n\n"
        f"## Sandbox Checks\n"
        f"- Failures: `{sandbox_result.get('failures', [])}`\n"
    )
    dossier_path.write_text(dossier, encoding="utf-8")

    return {
        "dossier": str(dossier_path),
        "manifest": str(manifest_path),
        "rollback_sql": str(rollback_path),
    }

