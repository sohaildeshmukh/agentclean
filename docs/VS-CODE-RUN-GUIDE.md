# AgentClean â€” VS Code setup and demonstration
Updated 22 October 2026. Project: C:\ai agent clean 1.0.

## 1. Open the correct folder
In VS Code choose File > Open Folder > C:\ai agent clean 1.0.
Use Terminal > New Terminal and select PowerShell. Do not open frontend/index.html; it is the older interface.

## 2. Start the already installed project
Run these commands:
```powershell
cd "C:\ai agent clean 1.0"
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\start.ps1
```
Open http://127.0.0.1:3000/dashboard. Wait for the launcher to say ready.
The services run in the background. Closing the terminal does not stop them. Repeating start.ps1 reuses responding AgentClean services.

For first-time installation on another Windows computer, install Python 3.10+ and Node.js 20.9+, open this folder, then run .\run.ps1. Internet is needed for dependency downloads. The launcher installs packages and delegates to start.ps1.

## 3. Demonstrate the working flow
1. Dashboard > New Cleaning Run.
2. Choose Use sample dataset, or Browse files for CSV/XLSX (first Excel worksheet only).
3. Enter requirements, e.g. "Trim whitespace, normalize dates, remove duplicates."
4. Keep Confirmation mode and click Profile Dataset.
5. Review column types. Open a column for evidence. Set explicit column rules where necessary.
6. If uncertain columns are present, acknowledge the column review below the table before preparing a confirmation-mode plan. Dates: leave ambiguous dates preserved unless you know the source order. Choose DMY for day/month/year or MDY for month/day/year. Choose the matching intended output; conflicting source/output orders can be rejected.
7. Click Review & start, inspect the listed operations, then Approve plan & execute.
8. Watch actual events in Agent trace. Results show recorded changes and unresolved checks.
9. Download cleaned CSV or Excel from Results. Download the untouched Original file from the summary.
10. Data preview supports search, pagination, original/cleaned switching, and cell inspection. Changed-cell comparisons are disabled after row removal when source alignment is unavailable.
11. Analysis displays computed missingness, distributions, categories, correlations, processing statistics and observations.
12. Report offers HTML download and Print / Save PDF. Reports and Datasets & History reopen saved local runs after restart.

## 4. Stop or restart
```powershell
.\stop.ps1
.\start.ps1
```
Use this after changing backend code or .env. stop.ps1 stops only processes whose PID and creation time match launcher records. It does not terminate arbitrary services using those ports.

If a port is occupied by another app, inspect it first:
```powershell
Get-NetTCPConnection -LocalPort 8000,3000 -State Listen |
  Select-Object LocalPort,OwningProcess
```
Stop that application from its own terminal. Do not blindly kill unrelated processes.

## 5. Check API and database separately
```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/runtime
Invoke-RestMethod http://127.0.0.1:8000/api/health
```
Runtime confirms the API is alive. Health reports configured Supabase connectivity; API readiness alone does not prove database connectivity. Settings also displays health.
Backend docs: http://127.0.0.1:8000/docs.

Existing Supabase configuration remains in the project-root .env. Do not paste credentials into chat or frontend files. Follow the existing README Supabase setup and run supabase/schema.sql in your own project if not already done.
No API key is needed for deterministic mock cleaning. Offline tests do not test your Supabase credentials.
Local original/result/report files remain available when a Supabase copy fails; the app reports the failure.

## 6. If the page or cleaning fails
First restart the managed services and refresh the page. Check:
```powershell
Get-Content .\backend-startup-error.log -Tail 40
Get-Content .\web-startup-error.log -Tail 40
```
A connection timeout does not cancel backend work. Reopen the saved run before retrying. Keep the original file.
The launcher binds to 127.0.0.1; this is a local demonstration, not a public deployment.

## 7. Technical explanation
- Next.js App Router, React, TypeScript and Tailwind build the routed interface.
- shadcn/ui with Radix supplies accessible dialog, sheet, tabs and form primitives; Lucide supplies icons.
- Recharts plots statistics computed by FastAPI/Pandas/NumPy.
- Deterministic roles profile, annotate, plan, execute and verify. The current mock provider performs no LLM inference.
- Splitâ€“Validateâ€“Transform helpers preserve uncertain values, validate typed parameters and record bounded warning examples.
- Only allowlisted functions execute. Retry attempts are bounded. Source bytes and versioned results are saved per run.
- Confirmation binds approval to the selected settings; changes require a fresh plan.
- SSE transports real workflow events to the browser.
- Supabase supports a cloud copy; local run storage provides recovery.
- scikit-learn supports the separate derived ML-ready export.

## 8. Honest limits
The whole master specification is not complete. Real LLM cleaning agents, LangGraph checkpoints, runtime pause/cancel/resume, automatic undo, authentication, public deployment hardening and broad comparative research remain pending.
Annotation confidence and the composite quality score are rule heuristics, not accuracy guarantees.
The benchmark is a small synthetic experiment; direct LLM results are unavailable unless configured. Starting a configured benchmark can incur provider charges. No superiority over ChatGPT or Claude has been established.
PDF uses the browser's print facility. HTML reports contain structured metadata, not embedded EDA charts.
Some UI features from the design prompt remain future work: full provenance after row changes, per-agent timing, full report/chart packaging, archival, and the complete benchmark harness.

## 9. Checks for developers
```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m backend.demo
cd web
npm run build
```
Tests use temporary local storage and disable external persistence. Do not commit .env, .venv, node_modules, runs, work or logs.

## Verification record (22 October 2026)
- 110 backend tests passed; one upstream Starlette/httpx deprecation warning.
- Frontend production build passed, including TypeScript.
- Seven page routes returned HTTP 200 on the running local server.
- Real-process demo passed: CSV/XLSX downloads, preserved source bytes, restart recovery; 8 source rows to 7 result rows, 1 unresolved value flagged, 12 actual trace events.
- Repeated start.ps1 reused running services without a port conflict.
- Interactive browser acceptance and a full accessibility audit were not completed. HTTP/build checks do not establish full visual or interaction correctness.
- Live Supabase connectivity and paid provider benchmarks were not exercised.

Stage 3 update: see STAGE-3.md. Current regression total is 121 passing tests. New uploads use representation-preserving CSV ingestion.
