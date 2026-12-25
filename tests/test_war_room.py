from pathlib import Path

from simulator.chaos_producer import generate_fixtures
from src.graph import run_war_room


def test_war_room_end_to_end(tmp_path: Path) -> None:
    baseline, dlq = generate_fixtures(out_dir=tmp_path)
    state = run_war_room(
        baseline_path=str(baseline),
        dlq_path=str(dlq),
        max_retries=2,
    )

    by_fp = {d["fingerprint"]: d for d in state["dossiers"]}
    assert "FP_BAD_STATUS" in by_fp
    assert by_fp["FP_BAD_STATUS"]["passed"] is True
    assert Path(by_fp["FP_BAD_STATUS"]["artifacts"]["manifest"]).exists()

    assert "FP_DUP_PK" in by_fp
    assert by_fp["FP_DUP_PK"]["passed"] is False
    assert Path(by_fp["FP_DUP_PK"]["artifacts"]["rollback_sql"]).exists()

    assert "FP_POISON_AMOUNT" in by_fp
    assert by_fp["FP_POISON_AMOUNT"]["passed"] is False
