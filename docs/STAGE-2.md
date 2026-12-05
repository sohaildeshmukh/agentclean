# AgentClean — Stage 2 cleaning layer and local startup

## What was fixed

The browser could not connect because the local app services were not running. Both were started and checked through HTTP. New background start/stop scripts keep the app running when its terminal closes, reuse an already running AgentClean instance, and stop only recorded processes whose creation times still match.

Project folder: **C:\ai agent clean 1.0**. No project was moved to OneDrive.

## VS Code: exact steps

1. Open VS Code → File → Open Folder → choose C:\ai agent clean 1.0.
2. Open Terminal → New Terminal and select PowerShell.
3. For this already installed project, run:

```powershell
cd "C:\ai agent clean 1.0"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\start.ps1
```

4. Open http://127.0.0.1:3000/ and refresh any old connection-error tab.
5. Use **Try sample dataset**, then **Run standardization**.
6. Open **Column validation outcomes** in the report. The sample's ambiguous 03/05/2025 date is preserved and flagged.
7. Select **Day / month / year** under ambiguous date interpretation and run again if that is the intended meaning. This turns that date into 2025-05-03.
8. Download cleaned CSV or XLSX. Original uploaded bytes remain in the local run folder.

To stop or restart services managed by the background launcher:

```powershell
.\stop.ps1
.\start.ps1
```

Do not run a second foreground launcher alongside these services. If you originally started an older run.ps1 terminal, stop it there first. A listener belonging to another application is reported and never killed automatically.

For a fresh installation, run .\run.ps1 once to install the dependencies and start services. It needs internet for dependency downloads. Daily startup with start.ps1 uses installed dependencies.

Check the running version:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/runtime | Format-List
Invoke-RestMethod http://127.0.0.1:8000/api/health | Format-List
```

Runtime reports stage 2 and mock mode. Health checks Supabase separately. No LLM key is required to clean data.

## Per-column rules

Expand **Column-specific rules** before cleaning:

1. Select the column.
2. Select a standardizer.
3. Set the needed context, such as phone region, currency or decimal separator.
4. Click **Add / replace column rule**.
5. Run standardization and review the report.

An explicit rule replaces automatic cell formatting for that column. Dataset-level operations such as dropping missing rows or duplicates still apply if selected. Only one explicit rule per column is allowed in this milestone.

The default invalid policy is **Keep original and flag for review**. Explicit alternatives replace invalid cells with missing values or reject the run. Original source files are retained in all cases.

## Implemented registry

| Standardizer | Supported behavior and limits |
|---|---|
| date | ISO/year-first dates, numeric dates with explicit or unambiguous order, English month names; invalid and ambiguous dates preserved |
| datetime | ISO dates/times, preserving timezone offsets and naive timestamps; no invented timezone |
| email | Syntax checks and domain normalization; username case preserved unless explicitly lowercased |
| phone | International E.164-shaped numbers; supported IN/US/GB national formats only with explicit region; syntax, not reachability |
| url | HTTP/HTTPS, IDNA host and IPv6 normalization; preserves path case, trailing slash, query and fragment; rejects credentials and unsafe schemes |
| ip | IPv4/IPv6 validation and compressed representation; zone identifiers unsupported |
| text / name | Outer whitespace, optionally repeated internal whitespace; no name rewriting |
| address / location | Whitespace only; no geocoding, postal verification or semantic correction |
| currency | USD/INR/EUR/GBP with explicit context for ambiguous dollars/bare amounts, selected decimal separator, strict grouping, no silent precision loss or exchange rates |
| percentage | Explicit percent-marked values and selected decimal separator; bare ratios are flagged |
| duration | Hours/minutes/seconds, HH:MM:SS and supported ISO PT syntax → ISO seconds; ambiguous HH:MM and calendar units flagged |
| temperature | Explicit C/F/K units, absolute-zero validation, conversion rounded to six decimals |

Date input order conflicting with a non-ISO output order is rejected to avoid reinterpretation on repeated runs. Use ISO output for cross-order conversion. If no date order is supplied, an ambiguous non-ISO output stays unchanged on a later run but is flagged for review. No implicit date interpretation is claimed.

Generic numeric conversion now keeps currency-marked values, uncertain comma decimals, leading-zero identifiers and values needing more than 15 digits of precision unchanged. Use an explicit currency rule when appropriate. Existing CSV ingestion can already infer numbers before cleaning; fully lossless ingestion is Stage 3.

## Result contract and integration

backend/cleaning_layer/base.py defines CleanResult:

- A copied original Series and transformed Series.
- Aligned valid, changed, invalid and missing masks.
- Exact counts, operation/version/validated parameters and structured warning codes.
- No input mutation or silent row removal.

backend/cleaning_layer/registry.py exposes an immutable allow-list of 14 standardizers. Every function has a strict Pydantic argument schema. Unexpected arguments, unapproved operations and missing columns are rejected before execution. GET /api/standardizers supplies the UI's available rules and parameter choices.

The workflow validates every operation's arguments before starting. Default text/date/contact operations call the new layer. The executor rejects unexpected schema or row-alignment changes. Existing bounded retries remain at two attempts; invalid plans are rejected before execution rather than retried.

Reports persist per-column counts and bounded examples of affected row positions. The Python contract contains complete masks; API/report examples are capped at 20 row positions per warning and 30 changed positions per operation. Counts cover all values. Positions refer to input data rows before row removal, not final CSV row numbers. Row-level provenance after deletions remains future work.

No source cells are copied into warning messages. The report and original dataset remain recoverable locally; audit summaries can also be reconstructed from the stored Supabase trace. Live Supabase behavior was not tested in this stage.

## Verification

Executed on 21–22 October 2026:

- **106 backend tests passed**, including the existing suite and every registered standardizer.
- Tests include valid/invalid/missing/mixed/empty inputs, whitespace/case, locale formats, ambiguous dates, repeated application, strict arguments, explicit policies, timeout handling, row alignment, source preservation and report recovery.
- **Next.js production build passed**, including TypeScript checking.
- **Real-process demo passed**: 8 source rows → 7 cleaned rows; one ambiguous value flagged; 12 trace events; CSV/XLSX downloads and fresh-process restart recovery passed; original bytes preserved.
- Local synthetic benchmark regression passed under its explicit conventions. This is not evidence of superiority over any LLM.
- Both live local services returned HTTP 200 and the backend reported stage 2.
- A browser inspection attempt was blocked by the tool's policy on the pre-existing connection-error tab. Interactive browser automation was not completed.
- One existing Starlette/TestClient compatibility deprecation warning remains.

Reproduce the checks:

```powershell
cd "C:\ai agent clean 1.0"
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -B -m backend.demo
cd web
npm.cmd run build
```

## Files changed

New: backend/cleaning_layer/{__init__,base,registry,standardizers}.py, tests/test_cleaning_layer.py, web/app/ColumnRules.tsx, start.ps1, stop.ps1, docs/STAGE-2.md.

Updated: backend/workflow.py, backend/main.py, backend/benchmark.py (explicit email policy), backend/demo.py, tests/test_api.py, web/app/page.tsx, run.ps1, README.md and CHECKLIST.md.

Source backups are in work/stage2-backup/. No credentials were changed or published.

## Remaining limits

This completes the initial Stage 2 cleaning milestone, not the full production specification. Agents remain deterministic mock components. Real LLM agents and LangGraph are pending.

Column processing has a cooperative 15-second deadline checked between batches of values and a 10,000-character string limit. These are guardrails, not an operating-system sandbox or hard memory limit. Use one backend worker. Authentication, concurrent-job coordination, full provenance and load testing remain future stages.

Stage 3 is next: lossless CSV/XLSX ingestion, more robust profiling, and review/confirmation for uncertain column annotations.
