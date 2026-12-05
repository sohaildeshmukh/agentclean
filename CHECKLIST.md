# AgentClean — master specification checklist



This checklist follows the ten stages in [the supplied master specification](docs/master-specification.md). Existing MVP features do not mean the full production specification is complete.



## Stage 1 — foundation



- [x] Inspect the actual C: project and preserve the existing FastAPI and Next.js stack.

- [x] Project-relative validated configuration and documented mock defaults.

- [x] Typed evidence, annotation, usage and manifest contracts.

- [x] Annotation provider interface and deterministic offline MockLLM.

- [x] Structured lifecycle logging without raw datasets or secrets.

- [x] Immutable uploaded source, versioned cleaned snapshots and atomic report manifest.

- [x] Restore saved reports and downloads after backend restart.

- [x] Preserve Supabase integration with a local recovery fallback.

- [x] Explicit mock-mode UI and review recommendations.

- [x] Offline regression tests and real-process startup/restart demonstration.

- [x] Update setup, configuration, limitations and Git exclusions.



## Stage 2 and connected workbench

- [x] Per-cell valid/invalid/missing/changed result contract and copied source values.

- [x] Fourteen allowlisted scalar standardizers with typed argument schemas.

- [x] Explicit ambiguity policies, bounded attempts, regression coverage.

- [x] Seven routed Next.js pages with shadcn/ui, Lucide and Recharts.

- [x] Backend-bound plan approval and real SSE events.

- [x] Server-paginated previews, original downloads, computed analytics.

- [x] HTML reports and browser print-to-PDF.

- [x] Idempotent background launcher and owned-process stop command.

- [ ] Full requested frontend acceptance: interaction/accessibility audit, all charts, archival, comprehensive provenance and benchmark metadata.



## Stage 3 — deterministic ingestion and annotation review

- [x] Preserve CSV textual representations; explicit empty-field policy.

- [x] Strict CSV structure/encoding checks and bounded ingestion.

- [x] XLSX formula preservation and first-sheet/format warnings.

- [x] Persist import policies and header mapping.

- [x] Full-column quality evidence and mixed numeric sample safeguards.

- [x] Enforce low-confidence acknowledgment in confirmation mode; record reviewed columns.

- [x] Regression tests, frontend build and process-restart demonstration.

- [ ] Provider-backed annotation (planned with agent integration).

See [Stage 3 guide](docs/STAGE-3.md) for limitations.



## Later stages



| Stage | Existing starting point | Remaining acceptance work |

|---|---|---|

| 2 — Cleaning | Approved operations, date/text/identifier/category helpers | Per-cell result contract, strict argument models, stronger validators and regression coverage |

| 3 — Profiling | CSV/XLSX uploads, computed profiles, sampled typed annotations | Lossless ingestion, stronger mixed-type handling, human review for uncertainty |

| 4 — Agent graph | Sequential deterministic roles, trace and bounded retries | LangGraph, structured plans, provider-backed agents, validation and persistent checkpoints |

| 5 — Preprocessing | Missing-value options, duplicates, outlier capping, derived ML export | Cell-level audit/provenance, reversible transformations, safe configurable policies |

| 6 — UI | Next.js upload, controls, streamed trace, previews, position-based change highlights | Conversational execution, column progress, review/approval flow, robust cancel/reconnect |

| 7 — EDA | Computed profiles, histograms, missingness chart | Complete EDA dashboard and validated narrative insights |

| 8 — Benchmarking | Small synthetic benchmark and optional direct LLM | Repeated trials, broader ground truth, same-model comparisons, full metrics/dashboard |

| 9 — Reports/chat | Saved run report, print-to-PDF, local guided helper | Dedicated HTML/PDF artifacts, validated follow-up intents and ambiguity confirmation |

| 10 — Hardening | Size limits, offline tests, local-only launcher | Authentication, concurrency, load testing, retention, deployment and full end-to-end evaluation |



## Evidence and external checks



See [Stage 1 guide](docs/STAGE-1.md) for commands and known limitations.



- Live Supabase connectivity was not exercised during offline tests.

- An opt-in OpenAI planner is implemented. Model-backed annotation and narration remain pending.

- Mock annotation confidence is a rule score, not measured model accuracy.

- No claim that AgentClean beats ChatGPT or Claude has been established.

- Keep the API on 127.0.0.1; this milestone is not ready for public deployment.


## Stage 4 — graph foundation milestone

- [x] Explicit LangGraph nodes for profiling, annotation, planning, compilation, execution, verification and recovery.
- [x] Typed structured plan and complete registry validation before transformation.
- [x] Candidate isolation, independent row/schema verification, bounded retry routing.
- [x] Measured stage timings and actual live stage events.
- [x] Final cell-change counts, separate type conversions, original-row mapping after removals.
- [x] Prevent overlapping cleaning writes to one dataset within the local backend process.
- [x] Optional provider-backed planning, exact approved-plan execution and available token/cost metadata.
- [ ] Provider-backed annotation and live provider evaluation.
- [ ] Durable graph checkpoints and restart/resume (saved final reports are already durable).

This is a graph foundation milestone, not completion of the entire Stage 4/provider specification.

## LLM planner integration

- [x] Explicit opt-in OpenAI plan generation using schema evidence without dataset cell samples.
- [x] Strict operation/argument validation and server-bound approval, including automatic-mode requests.
- [x] Persist approved operations, prompt/model identifiers, review notes and available usage.
- [x] Frontend planning selector and report metadata.
- [ ] Live provider test with configured credentials.

The latest outlier review also shows before/after flags and original-row references.
