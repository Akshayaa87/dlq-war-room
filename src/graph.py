from __future__ import annotations

from dataclasses import asdict
from typing import Any

from langgraph.graph import END, START, StateGraph

from src.forensics import analyze_dlq, load_contract
from src.patch_agent import draft_patch
from src.publisher import publish_incident_artifacts
from src.replay_sandbox import run_sandbox_replay
from src.state import WarRoomState


def load_incidents_node(state: WarRoomState) -> dict[str, Any]:
    clusters = analyze_dlq(
        baseline_parquet=state["baseline_path"],
        dlq_jsonl=state["dlq_path"],
    )
    return {
        "incidents": [asdict(c) for c in clusters],
        "current_index": 0,
        "retry_count": 0,
        "sandbox_failures": [],
        "dossiers": [],
    }


def draft_patch_node(state: WarRoomState) -> dict[str, Any]:
    incidents = state["incidents"]
    idx = state["current_index"]
    incident = incidents[idx]
    strategy, code = draft_patch(
        incident=incident,
        previous_failures=state.get("sandbox_failures", []),
        retry_count=state.get("retry_count", 0),
    )
    return {
        "patch_strategy": strategy,
        "patch_code": code,
    }


def sandbox_node(state: WarRoomState) -> dict[str, Any]:
    idx = state["current_index"]
    incident = state["incidents"][idx]
    result = run_sandbox_replay(
        baseline_path=state["baseline_path"],
        incident=incident,
        contract=state["contract"],
        strategy=state["patch_strategy"],
    )
    passed = bool(result["passed"])
    retries = state.get("retry_count", 0)
    next_retries = retries if passed else retries + 1
    return {
        "sandbox_passed": passed,
        "sandbox_failures": result["failures"],
        "replayed_rows": result["replayable"],
        "quarantined_rows": result["quarantined"],
        "retry_count": next_retries,
    }


def route_after_sandbox(state: WarRoomState) -> str:
    idx = state["current_index"]
    incident = state["incidents"][idx]
    if state["sandbox_passed"]:
        return "publish"
    if incident.get("auto_healable_hint") and state["retry_count"] <= state["max_retries"]:
        return "draft_patch"
    return "publish"


def publish_node(state: WarRoomState) -> dict[str, Any]:
    idx = state["current_index"]
    incident = state["incidents"][idx]
    sandbox_result = {
        "passed": state["sandbox_passed"],
        "failures": state["sandbox_failures"],
        "replayable": state.get("replayed_rows", []),
        "quarantined": state.get("quarantined_rows", []),
    }
    paths = publish_incident_artifacts(
        incident=incident,
        strategy=state["patch_strategy"],
        patch_code=state["patch_code"],
        sandbox_result=sandbox_result,
        retries_used=state["retry_count"],
    )
    record = {
        "fingerprint": incident["fingerprint"],
        "failure_type": incident["failure_type"],
        "strategy": state["patch_strategy"],
        "passed": state["sandbox_passed"],
        "retries": state["retry_count"],
        "failures": state["sandbox_failures"],
        "artifacts": paths,
    }
    dossiers = list(state.get("dossiers", [])) + [record]
    next_idx = idx + 1
    return {
        "dossiers": dossiers,
        "current_index": next_idx,
        "retry_count": 0,
        "sandbox_failures": [],
    }


def route_after_publish(state: WarRoomState) -> str:
    if state["current_index"] < len(state["incidents"]):
        return "draft_patch"
    return END


def build_war_room_graph():
    graph = StateGraph(WarRoomState)
    graph.add_node("load_incidents", load_incidents_node)
    graph.add_node("draft_patch", draft_patch_node)
    graph.add_node("sandbox", sandbox_node)
    graph.add_node("publish", publish_node)

    graph.add_edge(START, "load_incidents")
    graph.add_edge("load_incidents", "draft_patch")
    graph.add_edge("draft_patch", "sandbox")
    graph.add_conditional_edges(
        "sandbox",
        route_after_sandbox,
        {
            "draft_patch": "draft_patch",
            "publish": "publish",
        },
    )
    graph.add_conditional_edges(
        "publish",
        route_after_publish,
        {
            "draft_patch": "draft_patch",
            END: END,
        },
    )
    return graph.compile()


def run_war_room(
    baseline_path: str = "artifacts/baseline_orders.parquet",
    dlq_path: str = "artifacts/dlq_orders.jsonl",
    contract_path: str = "config/contracts.yaml",
    max_retries: int = 2,
) -> WarRoomState:
    app = build_war_room_graph()
    initial_state: WarRoomState = {
        "contract": load_contract(contract_path),
        "baseline_path": baseline_path,
        "dlq_path": dlq_path,
        "incidents": [],
        "current_index": 0,
        "patch_strategy": "",
        "patch_code": "",
        "sandbox_passed": False,
        "sandbox_failures": [],
        "replayed_rows": [],
        "quarantined_rows": [],
        "retry_count": 0,
        "max_retries": max_retries,
        "final_status": "COMPLETED",
        "dossiers": [],
    }
    return app.invoke(initial_state)

