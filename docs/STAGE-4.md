# Stage 4 — graph foundation and visible outcomes

## Implemented

- Real LangGraph control flow: Profiler → Annotator → Planner → approved-function Programmer → Executor → Verifier. Verification routes to the next operation or bounded Recovery (maximum two attempts), then final validation.
- Typed plans; all operation names/arguments validated before any transformation.
- Execution occurs on a copy; only verified candidates become working data. Approved row removal must exactly match the expected surviving rows.
- Real start/completion events, timestamps and measured stage durations. External LangSmith tracing is disabled for this graph so dataset state remains local.
- Per-operation outcomes and final cell differences, separate dtype changes, rows removed, and original-row mapping retained in the saved report.
- Original/cleaned preview and changed-row filters continue to work after duplicate or missing-row removal, including after backend restart.
- Report and result views explain unchanged quality scores. Scores currently measure missingness and duplicates, not every format correction.
- Local backend rejects concurrent writes to the same dataset. Frontend unlocks once the local result arrives; a configured cloud copy continues independently.

## Run in VS Code

1. File → Open Folder → `C:\ai agent clean 1.0`.
2. Open Terminal → New Terminal (PowerShell).
3. Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` if required.
4. Run `.\stop.ps1`, then `.\run.ps1` to install the new graph dependency and restart.
5. Open `http://127.0.0.1:3000/dashboard`.
6. Upload a CSV/XLSX or sample dataset, review columns/settings, review the plan and approve execution.
7. Open Results → **What actually changed**, inspect per-column counts and timings, then download cleaned CSV/Excel.
8. In Data preview choose Cleaned and Changed rows. Click a value to see its original data row and original value.

No new key or Supabase migration is required. Existing backend-only Supabase configuration is preserved. Old saved results stay readable; rerun an old dataset to produce the new metrics.

## Limits and next work

This is a **deterministic graph foundation**, not the full provider milestone. LLM-backed annotation/planning, usage/cost accounting, persistent LangGraph checkpoints, restart/resume and cancellation remain pending. A retry reruns the same approved operation from verified input; it does not invent a new rule. Final saved reports survive restart; in-flight graph state does not.

The per-dataset concurrency guard is for one local API process; distributed workers need shared locking/queues. Source-row lists add linear report storage. Changed-cell comparisons use displayed values and missingness; type-only conversions have a separate count. Validation detects structural errors and registered-rule issues, not all semantic mistakes. Reports can contain data: keep the project local and originals private.

No LLM accuracy, cost advantage or speed improvement is claimed without benchmark evidence.

## Verification

129 offline backend tests passed (including eight new graph/lineage checks). Frontend TypeScript and production build passed. A browser sample run completed with 8 → 7 rows, 19 final displayed-value/missingness changes, two column type conversions and one preserved date requiring review. These are sample-run observations, not benchmark accuracy measurements.
