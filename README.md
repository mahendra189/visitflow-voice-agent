# VisitFlow | Repair visit confirmation agent

A LangGraph-based interview-assignment prototype for ten synthetic home-appliance repair visits, three technicians and four waiting customers. No real calls, customer information, cloud deployment or client code. Designed for a reproducible text simulation rather than a production dialer.

## Demo and results
- [Three-minute walkthrough (MP4)](artifacts/Shramii_Assignment_Demo_v2.mp4) — real local UI and synthetic data.
- **52 automated tests passed** on this release snapshot.
- [Workbench preview](artifacts/Shramii_Hybrid_Workbench.png) · [Architecture](docs/FLOW.md) · [Integration plan](docs/INTEGRATION.md).

## Quick start (macOS; Python 3.12)
```sh
uv sync --python 3.12
uv run pytest -q
uv run python -m src.main
uv run python -m src.main --batch --output artifacts/batch-results.json
```

The default uses deterministic extraction through a LangChain prompt and Pydantic parser for repeatable tests. It does **not** claim an LLM inference. For real local LLM inference, run:
```sh
ollama list
uv run python -m src.main --case success_hindi --model qwen3.5:2b --output artifacts/local-model.json
```
The local LLM proposes fields, but safety flags, slot availability and database constraints remain deterministic. If the model is unavailable or outputs invalid JSON, the case is handed to a human. No audio/STT or telephony is required by the assignment.

## Actual PostgreSQL + MongoDB
The isolated demo uses existing local `initdb`, `pg_ctl`, `psql` and `mongod` binaries. It binds the project-owned instances to loopback on 55432 and 57017; data stays in ignored `.local-db/`. **Never point the snapshot demo at a production database**; it replaces its own demo schedule.
```sh
./scripts/start_db.sh
uv run python -m src.main --db
uv run python -m src.main --db --batch --output artifacts/batch-results.json
psql -h 127.0.0.1 -p 55432 -d shramii_demo -c "SELECT technician,slot,id,status FROM visits WHERE visit_day=CURRENT_DATE+1 AND status<>'cancelled' ORDER BY technician,slot;"
./scripts/stop_db.sh
```
MongoDB query and example document:
```python
from pymongo import MongoClient
logs=MongoClient("mongodb://127.0.0.1:57017").shramii_demo.agent_logs
print(logs.find_one({"_id":"03_contradiction"}))
print(list(logs.find({"human": True},{"_id":1,"reason":1})))
```

PostgreSQL holds normalized customers, technicians, visits, waitlist, call response records and final schedule. A partial unique index on technician/date/time excludes canceled reservations and blocks collisions, including concurrent insert attempts. MongoDB holds variable transcripts, extraction JSON, event lists and decision logs. A PostgreSQL transactional outbox with idempotent Mongo upsert avoids pretending cross-database transactions are atomic. In this demo cases run sequentially and replace a synthetic snapshot; a real integration would reserve/release individual visits in a row-locked transaction and use the outbox worker asynchronously.

## LangSmith (optional upload; mock data only)
No secrets are bundled. To generate two genuine hosted runs, configure your own LangSmith API key (never paste it into source or commit it):
```sh
# Set your key privately in the current shell; choose the endpoint for your region.
export LANGSMITH_ENDPOINT=https://aws.api.smith.langchain.com
./scripts/trace_pair.sh
```
Verify both run IDs in the `shramii-mock-voice` LangSmith project. Share links manually only after checking synthetic content. The human-handoff run is a failed customer confirmation, **not** an unhandled system error; a failed model call test may be run separately via unavailable model and inspected. Local JSON traces are not hosted LangSmith links.

## Flow / acceptance
- Calling agent records DTMF, invalid key and no-answer; routes confirmation/reschedule to Detail.
- Detail extracts issue/landmark/exact time, checks FAQ/price references and flags ambiguity, safety, contradictory response or DNC.
- Decision agent changes clear cancellations/confirmed reschedules, takes oldest *ready* waitlist entry for released slots; preserves unresolved slots as held and routes them to a human.
- All eight mandated edge cases are isolated regression tests; batch processes all ten visits on a shared schedule. Held entries reserve capacity but should not be dispatched.
- 10 bilingual labeled training examples in data/extraction.jsonl, not used to train anything.
- See docs/INTEGRATION.md and docs/FLOW.md; artifacts contain runner outputs, not claimed production metrics.

## Presenting it
Explain why LLMs interpret language but cannot authorize schedule mutations; why invalid/ambiguous cases stay held; why a SQL unique index is authoritative; and what a failure between PostgreSQL commit and Mongo delivery looks like. The default baseline is intentionally conservative, not open-ended multilingual NLU. Local model accuracy is limited; validate against unseen replies before using real data.

Interactive text demo: `uv run python -m src.main --interactive --model qwen3.5:2b`. Use synthetic values only. For one successful hosted model run and one deliberately failed model call followed by safe handoff, use `./scripts/trace_pair.sh` after configuring a LangSmith API key privately. This script does not share public links on its own.

## Interactive web workbench
```sh
uv run python -m src.web --port 8766
```
Open http://127.0.0.1:8766. Run a selected scenario, enter an original mock reply, choose baseline or local Qwen, run the full day or all eight independent cases, inspect extracted JSON and actual graph event history. The browser uses the actual LangGraph engine through a loopback-only HTTP API. Browser runs are in-memory simulations; the PostgreSQL/MongoDB verification remains the CLI workflow above. No live calls, external services or trace upload.

## Hardening and review
See docs/AUDIT_PLAN.md, docs/ADR-001.md, docs/shramii-voice-agent-threat-model.md and docs/SECURITY_REVIEW.md. The SQL `call_responses` table represents the current demonstration snapshot; `call_events` retains the immutable per-run history, and `audit_outbox` retains undelivered events. Both database destinations and server data directories are checked before writes. Run `uv run python -m scripts.retry_outbox` with the isolated instances running to retry a pending MongoDB delivery. The web server is local-only and validates input, host/origin, and one concurrent simulation; do not expose it publicly.

### Interview experience enhancements
- **Voice sample:** play a pre-rendered on-device synthetic greeting and matching branch with actual audio playback progress. Fixed simulated recordings only, no microphone, live telephony, cloud voice, or customer audio.
- **Execution timeline:** actual per-node wall-clock timings, total graph invocation duration, readable decisions and optional raw JSON.
- **Engine comparison:** run the deterministic baseline and local Qwen on exactly the same mock reply with separate fresh schedules; compare structured extracts, decisions and observed latency. A single comparison is not a benchmark or general accuracy measure.
- **Before/after:** actual slot changes with status labels, a human-review queue with specific handoff reasons, and ten-call batch outcomes.
- **QA:** `uv run pytest -q` (52 passing on the release snapshot); run the local web server, then `uv run --with playwright python scripts/browser_check.py` and `uv run --with playwright python scripts/experience_check.py`. The browser test confirms real comparison, timing, schedule differences, UI queue, local audio playback, mobile overflow and no page errors.

### Experimental System One quality review
Enable **System One reviewer** in the local web workbench. The deterministic booking decision is rendered first; the optional independent review of the same synthetic reply arrives asynchronously and does not alter the result. For a CLI graph demonstration, use `uv run python -m src.main --case success_hindi --model qwen3.5:2b --reviewer`. Tev1 scores are advisory and not calibrated safety probabilities. Run `uv run python -m scripts.benchmark_systemone` to reproduce the fixed 18-case synthetic evaluation; actual results are in artifacts/systemone-benchmark.json. See docs/ADR-002-system-one.md for why the model stays shadow-only and why interleaved cold latency matters. Review results are not hosted LangSmith traces.
