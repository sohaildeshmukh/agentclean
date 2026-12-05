# AgentClean (AI Agent Clean 1.0)

**Multi-Agent Intelligent Data Standardization and Preprocessing Platform**

This final-year project MVP profiles and safely standardizes tabular data. It uses a Next.js/React/TypeScript interface with Tailwind CSS and Recharts, backed by FastAPI and Pandas. Transformations use deterministic approved functions. An optional OpenAI planner generates a reviewable plan when explicitly enabled and selected. See docs/LLM-PLANNER.md for setup.

## Latest milestone — LLM-assisted planning

The local cleaning path now runs an explicit LangGraph workflow: profile → annotate → plan → approved-function compiler → execute → verify → bounded recovery → final validation. Reports include measured stage timings, final cell changes, type conversions and source-row mappings, including after duplicate removal. The quality score can remain unchanged after valid formatting corrections; inspect the new **What actually changed** section.

Rule-based mode makes zero model calls. Optional LLM plan generation is now available with explicit approval. Provider-backed annotation, persistent graph checkpoints and restart/resume are pending. Local saved results remain available after restart. No performance superiority is claimed.

After updating, run `.\stop.ps1` then `.\run.ps1` from `C:\ai agent clean 1.0`. See [Stage 4 details](docs/STAGE-4.md).

## Master specification status

Stages 1, 2 and the deterministic Stage 3 ingestion/review milestone are implemented, with a routed workbench frontend: plan approval, real SSE trace, saved-run history, paginated previews, deterministic EDA and HTML reports. The full ten-stage specification is **not complete**. LLM annotation and narration, persistent graph checkpoints and production hardening remain future work. See [VS Code step-by-step guide](docs/VS-CODE-RUN-GUIDE.md), [Stage 2 guide](docs/STAGE-2.md), [Stage 3 guide](docs/STAGE-3.md) and [current checklist](CHECKLIST.md).

The project stays in C:\ai agent clean 1.0, outside OneDrive. No API key is needed for mock cleaning. Existing Supabase settings remain supported.

## Run on Windows

1. Install Python 3.10 or newer and Node.js 20.9 or newer (Node includes npm).
2. Open PowerShell.
3. Run:

```powershell
cd "C:\ai agent clean 1.0"
.\run.ps1
```

The launcher creates the Python virtual environment, installs backend and web dependencies, starts FastAPI, then starts Next.js and opens the browser. Use http://127.0.0.1:3000 for the project. FastAPI docs are at http://127.0.0.1:8000/docs. Services run in the background. Use .\stop.ps1 to stop them and .\start.ps1 for subsequent launches. The first launch needs an internet connection to download packages.

If PowerShell blocks the script, run this once in that PowerShell window and then start it again:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\run.ps1
```

## First-time setup, step by step

1. Create your Supabase project and wait until its status is ready.
2. In Supabase SQL Editor, run `supabase/schema.sql`.
3. In Supabase API Keys settings, copy your Project URL and backend Secret key (or legacy service_role key).
4. In PowerShell, run `cd "C:\ai agent clean 1.0"`, then `if (-not (Test-Path .env)) { Copy-Item .env.example .env }` and `notepad .env`.
5. Fill in `SUPABASE_URL` and `SUPABASE_SECRET_KEY`, save, and close Notepad. Leave the legacy variable empty.
6. Run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` if PowerShell blocks scripts.
7. Run `.\run.ps1`; wait for the browser page at `http://127.0.0.1:3000`.
8. Upload a file or click **Use sample dataset**, then review the profile, run standardization, and export.
9. Settings shows actual API/database/storage health. An error about schema/table/bucket means step 2 needs to be repeated successfully.

The first launch may take a few minutes while package downloads complete. If `python` or `node` is not recognized, install the version listed above, close and reopen PowerShell, then try again.

## Workflow

1. Upload CSV or XLSX (15 MB maximum; up to 100,000 rows and 200 columns).
2. Review row and column counts, missing values, duplicates, type annotations, and example values.
3. Select safe transformations or enter a short supported goal. Supported goal words include dates, trim/whitespace, duplicates, missing median, drop missing, and cap outliers. Asking to flag or review outliers does not enable capping. Unknown phrases never run code.
4. Review the agent trace and before/after preview.
5. Export cleaned CSV or XLSX.

The project-help chatbot runs in local guided mode and does not send chat messages or dataset rows to an external AI service. The optional planner and benchmark use OpenAI when configured and explicitly requested. See [CHECKLIST.md](CHECKLIST.md) for phase-by-phase implementation status and remaining setup-dependent items.

The Next.js source is in `web/`; `run.ps1` starts the frontend and backend together. For frontend developer checks, run `npm run typecheck` or `npm run build` inside `web/` after dependencies are installed.

## Research alignment and safety

The workflow adapts the CleanAgent paper's Chat Manager, Column-type Annotator, Programmer/Planner, and Executor roles. The planner chooses only named operations from an allow-listed function registry in `backend/workflow.py`. It never executes generated Python. Operations follow Splitâ€“Validateâ€“Transform; a failed operation receives one retry, for a maximum of two attempts. See `REFERENCE.md` for the paper citation and scope.

Type-specific behavior includes conservative date normalization, high-confidence numeric conversion (90% parse rate), email/URL/phone/IP normalization for labeled columns, conservative category canonicalization, whitespace trimming, IQR outlier capping, missing-value handling, and exact duplicate removal. An optional ML-ready CSV applies median imputation and scaling to numeric columns and one-hot encoding to low-cardinality categorical columns. Date output can be selected as YYYY-MM-DD, MM/DD/YYYY, or DD/MM/YYYY. Ambiguous input dates should be reviewed by the user before relying on the result.

## Benchmark status

The benchmark button runs a reproducible synthetic dataset with known expected results and reports cell-level accuracy, elapsed time, and retry counts for DataAgent. The direct-LLM baseline runs only when you add a backend-only OpenAI key and model to `.env`; actual token usage is reported, and cost is calculated only when you enter the model providerâ€™s current per-million-token prices. No metrics are fabricated. The benchmark is a small demonstration dataset, not a general performance claim.

## Notes

- Uploaded datasets and cleaned exports are persisted in a private Supabase Storage bucket when configured; session data is also held in memory for current processing. Uploads, cleaned snapshots and reports also persist locally in runs/ across restarts. The memory cache holds up to 20 datasets; saved local runs are retained until manually removed.
- XLSX reads the first worksheet. Invalid values are preserved by conservative identifier normalization.
- `.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider` runs the backend tests.
## Check Supabase from the VS Code terminal

While the project is running, open a second VS Code terminal and run:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health | Format-List
```

A successful live check reports `persistence : supabase`, `database_connected : True`, and `storage_connected : True`. `local` means credentials are empty; `supabase-error` means check `.env`, the SQL schema/grant, and bucket. The app also verifies the database table and storage bucket for the top-right status.

## Supabase setup (persistent database and files)

1. Create a project at [supabase.com](https://supabase.com) and wait for it to finish setting up.
2. In your Supabase project, open **SQL Editor**, create a query, paste the contents of `supabase/schema.sql`, and run it. This creates the job table and a private storage bucket.
3. In Supabase, open **Project Settings â†’ API**. Copy the **Project URL** and the **service_role** key (keep this key private).
4. In PowerShell, from the project folder, run:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
notepad .env
```

5. Put the URL and key into `.env` like this, without quotes. Use the secret key on new projects; if you use a legacy key, leave `SUPABASE_SECRET_KEY` empty and uncomment the service-role line:

```text
SUPABASE_URL=https://your-project-id.supabase.co
SUPABASE_SECRET_KEY=your-supabase-secret-key
# Alternatively, for a legacy project only:
# SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
SUPABASE_STORAGE_BUCKET=dataagent-files
```

Save `.env`, close the app with Ctrl+C, and run `.\run.ps1` again. The top-right indicator should say **Supabase connected**. Never paste the Supabase secret/service_role key into frontend files, GitHub, screenshots, or chat. `.env` is excluded from Git. If you leave both settings empty, the app uses durable local storage in runs/ and retains data after stopping.

## Upload to GitHub

1. Sign in to GitHub in your browser and create a **new empty repository**. Do not add a README, license, or `.gitignore` there.
2. Open PowerShell and run these commands one at a time:

```powershell
cd "C:\ai agent clean 1.0"
git init
git add .
git status
git commit -m "Initial AI Agent Clean 1.0"
git branch -M main
git remote add origin https://github.com/YOUR-USERNAME/YOUR-REPOSITORY.git
git push -u origin main
```

Before committing, ensure private datasets in runs/ or any custom workspace, temporary backups in work/, credentials, and installed dependencies are excluded. If you configure a custom runs folder, add it to .gitignore before staging files.

Before committing, check `git status` and confirm `.env` is not listed. Replace `YOUR-USERNAME` and `YOUR-REPOSITORY` with the values from your GitHub repository page. GitHub may open a browser sign-in. After the push finishes, refresh your repository page to see the files.

## Current project scope

The main interface uses Next.js/TypeScript/Tailwind/Recharts. A lightweight static HTML fallback remains in `frontend/`. The benchmark uses a small fixed ground-truth dataset; a direct LLM run and its cost require your provider configuration. Supabase integration requires your project credentials and has not been tested against a live project. Review this MVP against your course rubric before submission.

## Benchmark setup

For an actual direct-LLM comparison, add `OPENAI_API_KEY`, `OPENAI_MODEL`, and (if you want cost calculation) the current `OPENAI_INPUT_COST_PER_MILLION` and `OPENAI_OUTPUT_COST_PER_MILLION` values to `.env`. Restart the backend and click **Run reproducible benchmark**. The key stays in the backend. With no key/model, the app measures only the local DataAgent workflow and labels the baseline unconfigured. The equivalent command is `python -m backend.benchmark`.

The agent activity trace streams from the backend while operations execute. The ML-ready export is an optional derived feature matrix; it is distinct from the cleaned CSV/XLSX export.

## Run reports

After each cleaning run, the dashboard shows a report with the file name, run times, chosen settings, actions, before/after row and quality metrics, annotations, and the agent trace. Select an older job in Recent jobs to reopen its locally saved report and download cleaned CSV/XLSX, including after a backend restart. Use **Print / Save as PDF** to keep or submit a copy. Rerun `supabase/schema.sql` in SQL Editor to add the report columns to an existing table.

## Project helper chatbot

The dashboard includes a local guided helper for project explanation, upload limits, quality-profile questions, safe cleanup choices, exports, and Supabase status. It does not send chat messages or data rows to an external model. It can suggest a cleaning goal, but you review the controls and start processing yourself.
