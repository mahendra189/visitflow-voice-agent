# VisitFlow — Shramii Voice AI Agent

**Mahendrakumar Nimbaram Suthar** · AI/ML internship assignment

A reproducible, local prototype for ten synthetic appliance repair appointments, three technicians and four waiting customers. It demonstrates safe confirmation, cancellation and rescheduling with three cooperating LangGraph agents. The required text simulator works without paid APIs or speech weights. The interruptible microphone demo is optional; no real phone calls or customer data.

## Run the assignment
Python 3.12, uv:
```sh
uv sync --python 3.12
uv run pytest -q
uv run python -m src.main
uv run python -m src.main --batch --output artifacts/batch-results.json
uv run python -m src.web --port 8766
```
Open http://127.0.0.1:8766. Run an individual scenario, compare extraction, run all eight mandatory cases or run the shared ten-call day. The default is a deterministic LangChain/Pydantic extraction path for reproducibility, not a claim of generative inference.

For genuine local English/Hindi structured extraction, run Ollama locally with `qwen3.5:2b` installed, then:
```sh
uv run python -m src.main --case success_hindi --model qwen3.5:2b
```

## Architecture / safety
- **Calling:** record keypad, invalid responses, no answer; route cancellation or detail collection.
- **Detail:** LangChain structured output, grounding checks, approved FAQ retrieval; extract issue, landmark and supported time in Hindi/English.
- **Decision:** deterministic policy checks urgency, contradictions, ambiguity, opt-out and technician capacity. A cancellation/move releases the old slot for a FIFO **pending offer**, which reserves capacity without confirming a waitlist booking. The future customer-confirmation integration is described in the design. Human-review cases retain/hold the original slot.
- PostgreSQL unique active technician/day/time constraint includes pending offers; MongoDB receives transcripts, extracted JSON and decision logs through a durable, retryable SQL outbox. The demo replaces its own synthetic snapshot; it is not a production scheduler.
- The web workbench is local-only. Browser simulations do not persist to the databases; use the CLI for database evidence.

[Agent flow](docs/FLOW.md) · [Integration design](docs/INTEGRATION.md) · [Security considerations](docs/SECURITY_REVIEW.md) · [Optional live demo](docs/LIVE_VOICE.md)

## Real database verification
Use locally installed initdb, pg_ctl, psql and mongod. These scripts create only dedicated project-owned database instances on loopback, ports 55432 and 57017.
```sh
./scripts/start_db.sh
uv run python -m src.main --db --batch --output artifacts/batch-results.json
psql -h 127.0.0.1 -p 55432 -d shramii_demo -c "SELECT technician,slot,id,status FROM visits WHERE visit_day=CURRENT_DATE+1 AND status<>'cancelled' ORDER BY technician,slot;"
```
MongoDB example:
```python
from pymongo import MongoClient
logs = MongoClient("mongodb://127.0.0.1:57017").shramii_demo.agent_logs
print(logs.find_one({"_id": "batch_03"}))
print(list(logs.find({"human": True}, {"_id": 1, "reason": 1})))
```
Stop the dedicated instances with `./scripts/stop_db.sh`. Never connect the snapshot demo to a production database.

## Results (final local snapshot)
- **95 tests passed** ([pytest output](artifacts/pytest.txt)).
- **8/8 mandatory cases** returned human; both success cases passed ([independent results](artifacts/results.json)).
- **10/10 shared batch cases** passed ([batch](artifacts/batch-results.json)): two pending offers, five human-review holds.
- Real PostgreSQL/MongoDB run: **10 call responses, 5 human handoffs, 2 pending offers, duplicate pending slot rejected, zero pending outbox** ([DB check](artifacts/final-db-check.json), [SQL schedule](artifacts/database_demo.json), [Mongo document](artifacts/mongo-example.json)).
- [10 manually labeled bilingual extraction examples](data/extraction.jsonl), no fine-tuning.
- [Three-minute narrated walkthrough](artifacts/VisitFlow_Final_Demo.mp4), based on actual screenshots and results.
- [Browser screenshots](artifacts/Shramii_Workbench_Tests.png) · [Live voice screenshot](artifacts/VisitFlow_Live_Desktop.png) · [Synthetic interruption test](artifacts/final-barge-verification.json).

## Hosted LangSmith evidence
These two hosted traces were generated on the earlier verified 52-test snapshot, not the final 95-test snapshot. The final local regression outputs above cover subsequent changes.
- [Successful model-backed reschedule](https://aws.smith.langchain.com/public/e8321683-b668-4af7-87db-57393da1eaec/r/39310d68-0a1c-4c06-83a6-a9a35af07cb7?start_time=2026-12-29T12%3A15%3A36.760448Z)
- [Failed model call and safe human handoff](https://aws.smith.langchain.com/public/e7cfb670-f5ac-4aab-910a-2df55790465a/r/84ee2f96-2aec-4c10-9a54-2a899ba2c45f?start_time=2026-12-29T12%3A15%3A48.880719Z)

No key or secrets are included. To generate your own traces, configure your LangSmith API key privately and run `scripts/trace_pair.sh`. Trace upload is opt-in. Local JSON artifacts are not hosted trace links.

## Optional local voice
See [LIVE_VOICE.md](docs/LIVE_VOICE.md). Open `/live` in the local browser, choose a synthetic appointment and click Start voice call to allow the microphone. Whisper handles English/Hindi speech; Tev1 System One classifies conversational intent; Qwen proposes grounded detail fields; KittenTTS speaks the prompt. Intent scores are advisory, not calibrated probabilities. Speech interrupts playback. Booking mutations still require the completed summary and explicit confirmation. The audio pipeline is interruptible turn-based inference, not real-time full-duplex streaming.

Model weights, virtual environment, database directories, local recordings and private environment values are excluded. Earlier local model/review and browser evidence files document their corresponding experiments. Scripts for previous walkthroughs are historical; the final video was rendered from the verified final evidence.

## Limits and next steps
Only synthetic scheduling. The waitlist offer is reserved but its later confirmation requires a separate customer-contact integration; no automatic booking is claimed. A production integration needs consent, persistent opt-out across future snapshots, signed webhooks, row-level locking, per-visit transactions, access controls, retention limits and validation on unseen speech. Real microphone/speaker echo performance varies by device; the included synthetic browser check does not establish real-world accuracy.
