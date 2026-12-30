# One-page booking-platform integration design
**Mock prototype · proposal only, no live integrations**

| Component | Contract / purpose |
|---|---|
| Booking API | `GET /visits?date=tomorrow`: ID, customer opt-in, technician and time. `POST /confirmation-jobs`: visit IDs and idempotency key. |
| Telephony adapter | Outbound call only for consenting customers. Signed `POST /webhooks/call-event` receives call ID, event ID, status or DTMF. A speech adapter supplies text transcript if available. |
| Agent service | Validate/normalize event, load latest booking version, run LangGraph. Return structured decision and audit reason. |
| Booking mutation | `PATCH /visits/{id}` with expected version + idempotency key, transaction; explicit cancellation/rebooking only; reserve a pending waitlist offer and require customer acceptance before confirmation. |
| Human queue | `POST /review-tasks` for unclear, urgent, full, unknown FAQ and opt-out; holds reservation and disables automatic dispatch. |
| PostgreSQL | customers, technicians, visits (unique active tech/date/slot), waiting_list (priority), call_responses, outbox. In production row-lock affected visits and waitlist; retry conflict after reread. |
| MongoDB | transcripts, extraction JSON, FAQ IDs, graph event and decision logs; unique case/event ID and retryable outbox delivery. |

**Failure handling:** authenticate webhooks; deduplicate by event ID; retry transient network errors with bounded backoff; no repeat calls after opt-out; no answer and invalid key create a bounded retry or human task, not a cancellation. If LLM fails, use human queue; if slot conflict, roll back and reread. On Mongo failure, keep pending outbox event and retry idempotently. No repair-cost hallucination; use approved FAQ only. Logs retain only necessary synthetic/demo data. No live customer calls in this assignment.

**Sequence:** Booking platform → confirmation job → telephony adapter → verified webhook → LangGraph → PostgreSQL transaction + outbox → MongoDB + human queue → booking status read/update. Production version uses authenticated APIs, queue-backed retries, tenant isolation and retention limits, not the demo snapshot method.
