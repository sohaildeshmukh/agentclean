# AgentClean — Stage 1 foundation

## Scope and current state

The 21 October 2026 master specification is the implementation target. Stage 1 adds configuration, structured logging, typed annotation contracts, a provider interface, offline MockLLM, and durable local workspaces to the existing app. It preserves the existing upload → profile → approved cleaning operations → preview → export milestone.

This is an incremental MVP, not a completed production system. Cleaning agents are deterministic components. MockLLM implements rules; it does not call a model. The optional existing direct-LLM benchmark is separate and runs only when explicitly invoked and configured. Neither mock annotation confidence nor the dashboard quality score proves accuracy against ground truth.

## Repository inspected

- `backend/main.py`: FastAPI endpoints, profiling, previews, streaming, exports.
- `backend/workflow.py`: deterministic planner and approved function registry, bounded retries, trace.
- `backend/supabase_store.py`: Supabase database and private Storage adapter.
- `backend/benchmark.py`: existing small synthetic benchmark and optional direct-LLM baseline.
- `web/`: Next.js 16.4, React 19.3, TypeScript, Tailwind 4 and Recharts.
- `frontend/`: older static fallback served on port 8000; primary UI is Next.js on port 3000.
- `tests/test_api.py`: existing regression suite.
- `run.ps1`, `requirements.txt`, `supabase/schema.sql`: launcher, dependencies and cloud schema.
- Python 3.12 and Pandas 2.3.3 were available in the existing virtual environment during implementation.
- The folder was not an initialized Git repository. No files or secrets were pushed.

## Added and changed

| Area | Implementation |
|---|---|
| Configuration | `backend/core/config.py`: Pydantic validation, project-relative paths, OS overrides for project .env |
| Contracts | `backend/core/models.py`: typed evidence, annotations, usage and manifests; unknown fields rejected |
| Provider interface | `backend/core/llm.py`: annotation provider protocol, no network adapter yet |
| Offline provider | `backend/core/mock_llm.py`: bounded sampled evidence, reason, type, rule confidence, review flag |
| Local workspace | `backend/core/workspace.py`: immutable uploaded bytes, schema-bearing JSON snapshots, atomic manifest replacement |
| Logging | `backend/core/observability.py`: JSON lifecycle events with run IDs, counters, timing, internal error codes; omits cells and credentials |
| API integration | upload/save/recover, locally saved reports and downloads, local history fallback when Supabase fails |
| Runtime | `GET /api/runtime`: mode, limits and readiness without contacting Supabase |
| UI | explicit mock mode, local storage label, warning display, review recommendation in annotations |
| Demo | `python -m backend.demo`: real temporary servers, upload, streaming clean, CSV/XLSX exports, restart recovery |
| Tests | isolated temporary workspaces; no cloud writes or changes to user datasets |

The launcher now checks `/api/runtime` for startup readiness so the readiness probe does not wait for a cloud database check. `/api/health` remains the explicit Supabase connection check.

## Local persistence

Default workspace: `C:\ai agent clean 1.0\runs\<UUID>\`.

- `source.csv` or `source.xlsx`: exact uploaded bytes.
- `original.json`: parsed original frame with table schema.
- `cleaned_<version>.json`: a complete cleaned snapshot for each successful save.
- `manifest.json`: source metadata, current cleaned snapshot pointer and full cleaning report.

Snapshot data is written before the manifest is atomically replaced. A failed result commit leaves the previous committed result readable. Source files cannot be overwritten by reusing an existing run ID. Run IDs and artifact names are validated; traversal paths are rejected. Snapshots use JSON, never pickle. In-memory cache eviction and backend restarts do not delete saved runs.

Supabase remains the configured cloud database and Storage service. Local workspaces provide recovery if it is absent or unavailable. Source and cleaned data are saved locally even when Supabase is connected. Local disk writes must succeed before a run is reported as saved. Cloud save failures are reported as warnings. No automatic cloud resynchronization is implemented yet.

## Configuration

Copy only missing variables from `.env.example` into your existing `.env`; do not overwrite credentials.

```dotenv
AGENTCLEAN_PROVIDER=mock
AGENTCLEAN_RUNS_DIR=runs
AGENTCLEAN_ANNOTATION_SAMPLES=12
AGENTCLEAN_REVIEW_THRESHOLD=0.8
```

Only `mock` is supported as the cleaning provider at this stage. Unsupported provider names fail validation. Relative workspace paths resolve from the project root, regardless of the terminal directory. Credentials never appear in the public Settings model or `/api/runtime`.

Review flags are recommendations visible in reports. They do not yet pause execution. Rule confidence is heuristic and not statistically calibrated. Full low-confidence human approval belongs to Stage 3/4.

## VS Code: run and inspect

1. Choose **File → Open Folder**, then select `C:\ai agent clean 1.0`.
2. Choose **Terminal → New Terminal** and select PowerShell.
3. If the app is already running, use that browser tab or stop its original terminal with Ctrl+C before restarting. Do not start a second copy. The launcher names occupied ports and process IDs; it does not kill unrelated processes.
4. Run:

```powershell
Set-Location "C:\ai agent clean 1.0"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\run.ps1
```

5. Open `http://127.0.0.1:3000`. Use **Try sample dataset**, review the preview, then run standardization. Review the actual trace, before/after data and report. Download cleaned CSV or XLSX.
6. In another terminal:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/runtime | Format-List
Invoke-RestMethod http://127.0.0.1:8000/api/health | Format-List
```

Runtime should show `agent_mode: mock`. Health shows `local` with empty cloud credentials, `supabase` only after the database and bucket checks succeed, or `supabase-error` when configuration/connection needs attention. Python terminal environment injection is not required: the backend loads the project's .env itself.

## Reproduce checks

After installing project dependencies:

```powershell
Set-Location "C:\ai agent clean 1.0"
.\.venv\Scripts\python.exe -B -m pytest -q -p no:cacheprovider
.\.venv\Scripts\python.exe -B -m backend.demo
Set-Location web
npm.cmd run typecheck
npm.cmd run build
```

The demo ignores the project's .env, removes cloud credentials from its own child processes, uses temporary folders and available loopback ports, and shuts down only its own servers. It does not touch your running app or retained datasets. The automated suite uses isolated temporary storage and a mocked cloud adapter.

## Known limitations and next stage

- No LangGraph graph, real LLM annotation/planning, persistent graph checkpoints, or per-user authentication yet.
- The existing function registry is retained. Stage 2 must introduce per-cell standardization result contracts, strict function argument schemas, improved validators and comprehensive adversarial regression tests.
- Existing pandas ingestion can infer numeric identifiers and lose leading zeroes in the parsed frame; exact source bytes remain preserved. Lossless ingest and mixed/ambiguous date review require later stages.
- JSON snapshots preserve common supported pandas dtypes but may round floating-point values and convert unsupported cell representations; raw uploads remain the authoritative source.
- Existing cell highlighting compares positions only when row counts match; it is not row-level provenance. Calibrated review workflow, full undo UI, repeated benchmark trials and validated narrative insights remain incomplete.
- Existing report printing is not the requested complete HTML/PDF report generator.
- Writes are atomic per manifest, not coordinated across concurrent processes. Run only one backend worker; simultaneous cleaning of the same dataset is not supported.
- Dataset parsing and profiling remain synchronous; row limits are checked after parsing. Large/complex XLSX files may consume substantial memory.
- Data and reports on disk are not encrypted by this app. Runs remain until manually removed; no retention scheduler or secure deletion is implemented.
- Local filesystem access follows the Windows user's permissions. The API has no authentication and should stay bound to 127.0.0.1 for this MVP.
- Live Supabase and external LLM connectivity were not exercised in offline checks. No comparison claim against ChatGPT or Claude is made.
- The existing Starlette TestClient/httpx compatibility deprecation warning is an upstream dependency concern; do not suppress it or claim it is a test failure.

Continue with Stage 2 after this independently testable foundation.

## Verification recorded on 21 October 2026

- Backend suite: **35 passed**, with one Starlette/TestClient compatibility deprecation warning.
- Next.js production build: **passed**, including TypeScript checking and static prerendering.
- Standalone frontend typecheck: **passed** before the final saved-report link edit; the final production build also type-checked that edit.
- Real-process offline demo: **passed**. Sample: 8 input rows, 7 output rows, 12 streamed trace events, zero LLM calls.
- CSV and XLSX downloads, recovery after stopping and starting a fresh backend process, original-byte preservation, and temporary-process cleanup: **passed**.
- Live Supabase credentials, external LLM providers, browser interaction automation and load testing were **not tested**.

### Files changed in this stage

New: backend/core/{__init__,config,models,llm,mock_llm,observability,workspace}.py; backend/demo.py; tests/conftest.py; tests/test_foundation.py; docs/STAGE-1.md; docs/master-specification.md.

Updated: backend/main.py; backend/workflow.py; backend/supabase_store.py; tests/test_api.py; web/app/page.tsx; frontend/app.js (storage label); run.ps1; requirements.txt; .env.example; .gitignore; README.md; CHECKLIST.md.

Original backend source backups are in work/stage1-backup/ and excluded from Git. No .env credentials were copied, modified or published.
