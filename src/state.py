from __future__ import annotations

from typing import Any, TypedDict


class WarRoomState(TypedDict):
    contract: dict[str, Any]
    baseline_path: str
    dlq_path: str
    incidents: list[dict[str, Any]]
    current_index: int
    patch_strategy: str
    patch_code: str
    sandbox_passed: bool
    sandbox_failures: list[str]
    replayed_rows: list[dict[str, Any]]
    quarantined_rows: list[dict[str, Any]]
    retry_count: int
    max_retries: int
    final_status: str
    dossiers: list[dict[str, Any]]

