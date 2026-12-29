# ADR-002 · Uncertainty-aware hybrid, advisory System One only
**Status:** Accepted for optional experimental review, NOT a booking authority.

## Decision
Keep the assignment's three required agents as the authoritative path: explicit keypad → Qwen or deterministic extraction → deterministic scheduling policy. Add an optional independent Tev1 reviewer checking the raw customer reply against five typed questions: intent, urgent safety hazard, stop-contact request, contradictory availability and ambiguous timing. It never writes schedule fields or chooses a technician. No reply skips language review. Missing/invalid results are disclosed, not substituted.

The local CLI can include the advisory read-only LangGraph node after the final action/handoff with `--reviewer`. The browser deliberately renders the primary policy result first, then requests advisory review using a short-lived, bounded, server-issued run ID. The reviewer endpoint accepts no client-supplied booking decision, no arbitrary model URL, and no real contact data. Review can be slow or unavailable without delaying the already-completed decision. Shared local model/GPU resources can still contend during concurrent future runs, so no throughput or latency guarantee is made.

Why asynchronous? Actual dual-run observation: Qwen produced a confirmed booking, the Tev1 review took ~17.6 s on a model switch, and the combined sequential run took ~19.5 s, whereas the fixed warmed benchmark median was ~657 ms. Warm figures do not represent cold or interleaved model performance.

## Fixed synthetic evaluation (18 separate mock replies)
18/18 requests returned valid scores. Intent: 7/18 matched manual labels. At 0.80 advisory threshold:
| Flag | TP | FP | TN | FN |
|---|---:|---:|---:|---:|
| Urgent | 1 | 2 | 14 | 1 |
| Opt-out | 2 | 1 | 15 | 0 |
| Contradiction | 0 | 3 | 14 | 1 |
| Ambiguity | 1 | 2 | 14 | 1 |

3 missed flags and 8 false flags across four labels, not 72 unique customer outcomes. Two clear opt-out ground-truth labels were corrected after first reporting; predictions and threshold were unchanged. Raw model scores are not calibrated safety probabilities. The synthetic set is small, not an external benchmark or a claim about generalization. The model classified an adversarial confirmation as cancel. These observations directly rule out authoritative use at this stage. Evidence: artifacts/systemone-benchmark.json.

## What makes it stronger
- Separate interpretation, deterministic business constraints and uncertainty review. A second model cannot cause unsafe action.
- Actual empirical failure analysis and latency evidence instead of claiming a second model automatically improves accuracy.
- Independent review is visible with raw scores and discrepancies. In the UI it runs asynchronously; the primary decision stays stable.
- Evidence indicates investigation opportunities for a future calibrated or stronger reviewer, preferably evaluated on real, consented representative data; no live use now.

References: https://docs.ollama.com/capabilities/decision and https://ollama.com/library/tev1. Only installed `tev1:0.8b` via local Ollama used. No external API key or cloud inference.
