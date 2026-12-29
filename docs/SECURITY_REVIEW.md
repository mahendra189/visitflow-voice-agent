# Security and architecture review — final local evidence

**Disposition:** hardened local mock only, not an internet-facing release.

| Finding | Before | Fix and verification |
|---|---|---|
| S1 High impact configuration risk | Snapshot could be pointed at another database. | src/store.py:35–59: exact loopback URI allowlist and actual project-owned database-directory verification. Unsafe URI tests passed. |
| S2 Medium model integrity | Free-field hallucinations and omitted times could affect scheduling. | src/agents.py:69–105: source-grounded fields, allowed slots, exact-label recovery only, bounded Qwen call. Mock malicious model test and actual Hindi/English model run passed. |
| S3 Medium safety | Opt-out and urgent text could be missed with invalid/cancel/no keypad. | src/agents.py:143–194: pre-route guards, human handoff without releasing capacity. Regression tests passed. |
| S4 Medium duplicate schedule mutation | Repeated cancellation could allocate the already freed slot again. | src/agents.py:189 and src/store.py:60–94: canceled visits cannot release again; duplicate event replay cannot replace a newer snapshot. Tested via graph and actual DB. |
| S5 Medium data durability | Mongo startup failure could prevent a local commit; latest snapshot overwrote call records. | src/store.py:22–26, 60–111: append-only per-run SQL history and durable outbox, project-owned Mongo upserts. Actual outage/recovery and duplicate replay passed. |
| S6 Medium local web request abuse | Loose request validation and no response CSP, concurrent runs unbounded. | src/web.py:24–113: strict schema, exact host/origin, bounded request sizes, allowlisted assets, one in-flight run, CSP/permissions headers. Actual HTTP tests and Playwright passed. |
| S7 Low FAQ reliability | Keyword retrieval gave a direct approved answer; no explicit LangChain grounded response step. | src/agents.py:115–139: retrieved approved context and exact-answer gate; unknown price goes to human. Real local model returned the approved ₹299 inspection fee, not a repair quote. |
| S8 Dependency/secret hygiene | Runtime dependencies not separately audited. | 44 pinned runtime dependencies scanned using pip-audit; no known advisory matches, no skipped packages. Secret/config/local DB directories excluded. This is not a guarantee of absence of vulnerabilities. |

## Verified locally
- 39 automated tests (8 required cases, graph, API, injection, replay, input boundaries, JSONL).
- 10-call full-day batch: all ten expected outcomes passed; 2 waiting customers allocated, 5 original visits held for review, 4 original visits confirmed/rescheduled and one canceled.
- Real PostgreSQL duplicate active slot rejected; MongoDB deliberately stopped and one SQL audit event remained pending, then delivered once after restart. Duplicate replay delivered zero additional events; historical replay preserved a newer schedule.
- Real Qwen 3.5 2B: free-text Hindi, free-text English, approved FAQ + labeled exact slot passed. No claim of general multilingual accuracy.
- Browser: desktop cancellation, Hindi baseline, all eight cases, full-day flow, reset, mobile overflow check, actual local Qwen, no captured JS page errors.
- Evidence in artifacts/pytest.txt, artifacts/db-hardening-checks.json, artifacts/hardened-local-model.json, artifacts/browser check outputs, artifacts/dependency-audit.json.

## Assignment acceptance / remaining
All specified local artifacts are present: three agents, scenario and batch, LangGraph/LangChain/RAG, both databases and queries, eight cases, 10 JSONL, integration page, flow diagram, README and 3-minute demonstration. **Two hosted LangSmith trace links still require a privately configured key; the repository has not been published or submitted.** The local trace/outage tests are not hosted links. Review with candidate first. Recommend running scripts/trace_pair.sh with the owner's key and checking successful and failed-call traces before authorized sharing.

Production deployment is deliberately out of scope: authentication/authorization/tenancy, TLS, signed webhooks, consent and opt-out registry, real data retention, monitored queue, real load testing, backup/restore and incident response would require a separate deployment plan.
