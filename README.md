# DLQ War Room

An event-driven incident response agent for streaming dead-letter queues (DLQs), built with **LangGraph**, **Polars**, **Pandera**, **OpenRouter/Ollama**, and **Rich**.

## Plain-English Summary

When a data stream sends broken or changed records, engineers usually waste hours digging through logs and guessing whether a replay will duplicate orders. This project groups failures into incidents, tests a repair on a copy of the data, blocks unsafe replays (like duplicate IDs or corrupt amounts), and writes a dossier, replay manifest, and rollback SQL file for review.

## Stack

- **Graph & Retries:** LangGraph (`src/graph.py`, `src/state.py`)
- **Forensics & Sandbox:** Polars + YAML contracts (`config/contracts.yaml`, `src/forensics.py`, `src/replay_sandbox.py`)
- **Patch Drafting:** OpenRouter (`OPENROUTER_API_KEY`) with deterministic fallback (`src/patch_agent.py`)
- **Artifacts & CLI:** JSON replay manifests, rollback SQL, Markdown dossiers (`src/publisher.py`), Rich table (`src/cli.py`)

## Quick Start

```bash
source .venv/bin/activate
PYTHONPATH=. python3 -m src.cli
pytest -q
