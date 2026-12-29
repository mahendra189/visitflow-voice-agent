# Threat model — Shramii local mock prototype

## Scope and assumptions
Local Mac loopback web UI, CLI, LangGraph state, LangChain/Qwen on loopback, project-owned PostgreSQL/MongoDB. Ten synthetic bookings only. No public hosting, real phone numbers, live payments, real customer data or privileged access. Hosted LangSmith is explicitly opt-in and not configured. A malicious website/local process or adversarial mock transcript can try to influence the system. This is not a threat model for a real repair platform.

## Boundaries and assets
Browser → HTTP handler (host/origin, body limit, strict schema, no cross-origin requests) → graph (typed state) → model (untrusted text/output) → deterministic decision (validated fields and no tools) → dedicated PostgreSQL (slot integrity, audit/outbox) → MongoDB (retryable evidence). Local model and trace credentials remain environment-only; external trace export requires explicit flag and key.
```mermaid
flowchart LR
 Browser[Local browser] -->|bounded same-origin JSON| API[Loopback API]
 API --> Graph[LangGraph state]
 Graph -->|untrusted text| Model[Local Qwen]
 Model -->|validate evidence| Graph
 Graph --> Policy[Deterministic policy]
 CLI[CLI] --> Policy
 Policy -->|demo snapshot + durable events| PG[(Dedicated Postgres)]
 PG -->|idempotent outbox| Mongo[(Dedicated MongoDB)]
 Graph -. explicit opt-in only .-> LS[LangSmith]
```

| ID | Finding / attack path | Likelihood / impact in demo | Mitigation and test |
|---|---|---|---|
| T01 | Configuration error points snapshot deletes at a real database | Low / high potential | Exact loopback/port/db allowlist; documented dedicated path; configuration rejection test |
| T02 | Adversarial reply/model fabricates issue, address, slot or FAQ price; tries to override do-not-call | Medium / medium | Ground fields in text; deterministic guards; approved FAQ answer or human; injection/unknown tests |
| T03 | Repeat cancellation frees an already-released slot and introduces duplicate waitlist booking | Medium / medium | Idempotent route; one active slot invariant and unique SQL index |
| T04 | Untrusted site sends local HTTP request / DNS rebinding / path traversal | Medium / medium | Exact Host and allowed Origin; no CORS; strict JSON/input limits; static path allowlist and CSP; HTTP tests |
| T05 | Slow provider or simultaneous requests consume local resources | Medium / low | Local model timeout, one active request; reject busy, no arbitrary model URL |
| T06 | Mongo fails after schedule commits; log loss or duplicate event | Medium / medium | Append-only SQL event and durable outbox; idempotent Mongo history upsert, pending/recovery test |
| T07 | Accidentally expose real data/credentials in repository or hosted traces | Low / high potential | Synthetic data only; ignored secrets and database dirs; no automatic upload; review before sharing |
| T08 | Unauthorized public deployment or untrusted LAN access | Not in current scope | Bind loopback only; production auth/TLS/tenant isolation and consent checks required before internet exposure |

Residual: local OS users can read/change their own demo data; no authenticated multi-user access, production rate limiter, signed webhooks, live consent registry, or formal dependency vulnerability attestation. Never deploy the prototype unchanged to a public host.
