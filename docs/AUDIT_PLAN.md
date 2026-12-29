# Assignment cross-check & hardening plan

Scope: synthetic repair service, 2-day take-home. The browser is an optional local text simulation, not a live customer service or public deployment. Avoid unrelated microservices or production infrastructure.

| Assignment requirement (3-page PDF) | Existing evidence / gap | Planned action |
|---|---|---|
| Calling agent: 1 confirm, 2 cancel, 3 reschedule; invalid/no answer logged | LangGraph calling route, required tests; opt-out with non-detail keypad could be missed | Preserve explicit safety signals on every route; repeat-event guard |
| Detail agent: Hindi/English issue, landmark, time; structured JSON | Qwen and Pydantic; hallucinated fields could be taken as evidence | Ground fields in source, timeouts; ambiguous/fail-closed path |
| Decision agent: 10 bookings, 3 techs, 4 waitlist; release/reallocate; human urgent/unclear reason | Full day verified; repeated cancellation can release same slot twice in programmatic use | Guard repeat cancellation and preserve one active reservation |
| LangGraph, LangChain, RAG, LangSmith | Graph, prompt/parser and local Qwen; lexical FAQ returned verbatim; no hosted traces | Grounded LangChain RAG response, explicit unknown path; trace pair script with secret-free configuration |
| PostgreSQL + Mongo, SQL schedule query; log document/query; prevent double booking | Real batch, unique index, Mongo document retrieved; snapshot replaces history, arbitrary database URI, Mongo outage blocks before commit | Restrict demo database destination, append-only audit records, retryable outbox and outage test |
| Eight test cases | 8/8 baseline and 16 total tests incl. web | Regressions for repeated cancellation, missing/injected fields, known FAQ, malformed requests, unsafe DB destinations, outbox recoverability |
| 10 JSONL fine-tuning examples (no training) | 10 labeled bilingual examples | Validate each output against Pydantic schema |
| Integration design page and graph diagram | Markdown/Mermaid, production design proposed | Add trust boundary diagram, clarify transaction versus snapshot, review checklist |
| Repo, README, 3-minute demo, traces, test results | Local repo staged, video and docs; no hosted links/public repo | Refresh validation evidence, preserve local work; user reviews and configures LangSmith, publishes only when authorized |

## Order
1. Functional integrity: explicit consent, evidence-grounded extraction, safe FAQ, duplicate state changes.
2. Security and data durability: input contract, browser boundaries, local-only DB guard, persistent audit events and recoverable outbox.
3. Verification: unit/API tests, real database outage & recovery, real local Qwen, browser tests, clean repository checks and submission checklist.

Use the architecture, system-design, code-review, testing-strategy and deployment-readiness skills; apply OpenAI's public security-threat-model and security-best-practices review guidance. No claim of formal security certification or production readiness.
