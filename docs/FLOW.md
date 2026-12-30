# Flow diagram

```mermaid
flowchart TD
  A[Mock call: press 1, 2, or 3] --> B[Calling agent: save response]
  B -->|Confirm or reschedule| C[Detail agent: Hindi/English extract]
  B -->|Cancel, invalid key, no answer| D[Decision agent]
  C --> E[Retrieve approved FAQ; unknown -> human]
  E --> D
  D -->|Explicit cancel| F[Release slot; FIFO pending offer (not booked)]
  D -->|Complete details + available slot| G[Confirm or move visit atomically]
  D -->|Unclear, urgent, opt-out, full| H[Human queue; hold original slot]
  F --> I[(PostgreSQL: schedule + response + outbox)]
  G --> I
  H --> I
  I --> J[(MongoDB: transcript + JSON + decisions)]
```

State is serializable. The LangGraph flow enforces conditional branches; the deterministic policy, not the LLM, controls all changes. Explicit opt-out never triggers another automated call; urgent/contradictory/uncertain requests do not free the original reservation without a human. Every call gets one reason.
