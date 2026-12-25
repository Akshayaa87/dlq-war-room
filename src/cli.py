from __future__ import annotations

from dotenv import load_dotenv
from rich.console import Console
from rich.table import Table

from simulator.chaos_producer import generate_fixtures
from src.graph import run_war_room


def main() -> None:
    load_dotenv()
    console = Console()
    baseline, dlq = generate_fixtures()
    state = run_war_room(baseline_path=str(baseline), dlq_path=str(dlq))

    table = Table(title="DLQ War Room — Incident Triage & Replay Report")
    table.add_column("Fingerprint", style="cyan")
    table.add_column("Failure Type")
    table.add_column("Strategy", style="magenta")
    table.add_column("Sandbox")
    table.add_column("Retries", justify="right")
    table.add_column("Dossier Path")

    for d in state.get("dossiers", []):
        verdict = "[green]PASS[/green]" if d["passed"] else "[yellow]QUARANTINE[/yellow]"
        table.add_row(
            d["fingerprint"],
            d["failure_type"],
            d["strategy"],
            verdict,
            str(d["retries"]),
            d["artifacts"]["dossier"],
        )

    console.print(table)


if __name__ == "__main__":
    main()

