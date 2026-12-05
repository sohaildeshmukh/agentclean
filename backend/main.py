"""DataAgent: a deterministic, allow-listed data cleaning API."""
from __future__ import annotations

import io
import json
import math
import re
import time
import queue
import threading
import uuid
from typing import Any, Literal

import numpy as np
import pandas as pd
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, ConfigDict
from backend.workflow import run_workflow, _is_identifier_label
from backend.outlier_review import iqr_bounds, flagged_mask
from backend.supabase_store import SupabaseStore
from backend.core.config import PROJECT_ROOT, Settings
from backend.core.mock_llm import MockLLM
from backend.core.observability import configure_logging, log_event
from backend.core.workspace import RunWorkspace, WorkspaceError

from backend.ingestion import ingest, IngestionError
from backend.cleaning_layer.base import ColumnRule
from backend.cleaning_layer.registry import describe_registry

SETTINGS = Settings.from_env()
WORKSPACE = RunWorkspace(SETTINGS.runs_dir)
configure_logging()

app = FastAPI(title="AI Agent Clean 1.0", description="Safe multi-agent data standardization MVP")
app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:3000", "http://localhost:3000"], allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
DATASETS: dict[str, dict[str, Any]] = {}
STORE_CONFIG_ERROR = False
try:
    STORE = SupabaseStore.from_env()
except (RuntimeError, ValueError):
    STORE = None
    STORE_CONFIG_ERROR = True
    log_event("storage_configuration_error", error_code="SUPABASE_CONFIGURATION")
MAX_UPLOAD_BYTES = SETTINGS.max_upload_bytes
MAX_ROWS = SETTINGS.max_rows
MAX_COLUMNS = SETTINGS.max_columns
ACTIVE_RUNS: set[str] = set()
ACTIVE_RUNS_LOCK = threading.Lock()


def _dataset_state(dataset_id: str):
    """Restore a known local run after a server restart or cache eviction."""
    if dataset_id in DATASETS:
        return DATASETS[dataset_id]
    try:
        state = WORKSPACE.load(dataset_id)
    except WorkspaceError as exc:
        log_event("workspace_load_failed", dataset_id, error_code="WORKSPACE_READ")
        raise HTTPException(503, "Stored run could not be loaded. The source file is preserved.") from exc
    if state is not None:
        if len(DATASETS) >= 20:
            DATASETS.pop(next(iter(DATASETS)))
        DATASETS[dataset_id] = state
    return state


@app.get("/api/runtime")
def runtime_info():
    """Readiness and capabilities without a cloud connection check or secret values."""
    from backend.llm_planner import configuration
    return {"planner": configuration(), "ok": True, "service": "AgentClean", "stage": 4, "workflow_engine": "langgraph", "agent_mode": "mock",
            "provider": MockLLM().usage().model_dump(),
            "local_persistence": True, "real_llm_agents_available": configuration()["configured"],
            "annotation_review_threshold": SETTINGS.review_threshold,
            "limits": {"upload_bytes": MAX_UPLOAD_BYTES, "rows": MAX_ROWS, "columns": MAX_COLUMNS}}


@app.get("/api/standardizers")
def standardizers():
    return {"standardizers": describe_registry()}


@app.get("/sample_data.csv")
def sample_data():
    return FileResponse(PROJECT_ROOT / "sample_data.csv", media_type="text/csv",
                        filename="sample_data.csv")


def clean_scalar(value: Any) -> Any:
    if value is None or pd.isna(value):
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    return value.item() if isinstance(value, np.generic) else value


def profile(df: pd.DataFrame) -> dict[str, Any]:
    columns = []
    numeric_summary = []
    missing_cells = int(df.isna().sum().sum())
    duplicate_rows = int(df.duplicated().sum())
    for name in df.columns:
        series = df[name]
        nonnull = series.dropna()
        inferred = str(series.dtype)
        if pd.api.types.is_object_dtype(series) or pd.api.types.is_string_dtype(series):
            if len(nonnull):
                numeric = pd.to_numeric(nonnull, errors="coerce").notna().mean()
                dates = pd.to_datetime(nonnull, errors="coerce", format="mixed").notna().mean()
                unique_rate = nonnull.nunique() / len(nonnull)
                if numeric >= .9:
                    inferred = "numeric (suggested)"
                elif dates >= .8 and ("date" in str(name).lower() or "time" in str(name).lower()):
                    inferred = "date (suggested)"
                elif unique_rate <= .2:
                    inferred = "category (suggested)"
                else:
                    inferred = "text"
            else:
                inferred = "text"
        duplicate_values = max(0, int(len(nonnull) - nonnull.nunique()))
        columns.append({
            "name": str(name), "dtype": inferred, "missing": int(series.isna().sum()),
            "missing_pct": round(float(series.isna().mean() * 100), 1) if len(df) else 0,
            "unique": int(series.nunique(dropna=True)), "duplicate_values": duplicate_values,
            "samples": [clean_scalar(v) for v in nonnull.head(3).tolist()],
            "whitespace_cells": int(nonnull.astype(str).ne(nonnull.astype(str).str.strip()).sum()),
            "null_marker_cells": int(nonnull.astype(str).str.strip().str.casefold().isin(["na", "n/a", "null", "none", "nan", ""]).sum()),
            "numeric_parse_rate": round(float(pd.to_numeric(nonnull, errors="coerce").notna().mean()), 4) if len(nonnull) else None,
            "leading_zero_cells": int(nonnull.astype(str).str.fullmatch(r"[+-]?0[0-9]+").sum()),
            "evidence_scope": "Full-column counts; examples are bounded.",

        })
        if pd.api.types.is_numeric_dtype(series) and len(nonnull) and len(numeric_summary) < 20:
            values = nonnull.astype(float).replace([np.inf, -np.inf], np.nan).dropna()
            if not len(values):
                continue
            bounds = iqr_bounds(values) if not (pd.api.types.is_bool_dtype(series) or _is_identifier_label(str(name).casefold())) else None
            outliers = int(flagged_mask(values, bounds).sum()) if bounds else 0
            bins = min(10, max(1, int(np.sqrt(len(values)))))
            counts, edges = np.histogram(values.to_numpy(), bins=bins)
            numeric_summary.append({
                "name": str(name), "count": int(len(values)), "mean": clean_scalar(values.mean()),
                "median": clean_scalar(values.median()), "min": clean_scalar(values.min()),
                "max": clean_scalar(values.max()), "std": clean_scalar(values.std()), "outliers": outliers,
                "histogram": [{"start": clean_scalar(edges[i]), "end": clean_scalar(edges[i + 1]), "count": int(counts[i])} for i in range(len(counts))],
            })
    total_cells = max(1, int(len(df) * len(df.columns)))
    quality_score = round(max(0.0, 100 * (1 - min(1.0, (missing_cells + duplicate_rows) / total_cells))), 1)
    return {"rows": int(len(df)), "columns": int(len(df.columns)), "duplicate_rows": duplicate_rows,
            "missing_cells": missing_cells, "quality_score": quality_score,
            "quality_score_formula": "100 × (1 − min(1, (missing cells + duplicate rows) / total cells))",
            "column_profile": columns, "numeric_summary": numeric_summary}

def records(df: pd.DataFrame, limit: int = 30) -> list[dict[str, Any]]:
    safe = df.head(limit).astype(object).where(pd.notna(df.head(limit)), None)
    return [{str(k): clean_scalar(v) for k, v in row.items()} for row in safe.to_dict(orient="records")]


@app.get("/api/health")
def health():
    if not STORE:
        return {"ok": True, "service": "AI Agent Clean 1.0", "persistence": "supabase-error" if STORE_CONFIG_ERROR else "local", "local_persistence": True, "agent_mode": "mock", "database_connected": False, "storage_connected": False, "chatbot_mode": "local-guided"}
    try:
        STORE.check_connection()
        return {"ok": True, "service": "AI Agent Clean 1.0", "persistence": "supabase", "local_persistence": True, "agent_mode": "mock", "database_connected": True, "storage_connected": True, "chatbot_mode": "local-guided"}
    except Exception:
        return {"ok": True, "service": "AI Agent Clean 1.0", "persistence": "supabase-error", "local_persistence": True, "agent_mode": "mock", "database_connected": False, "storage_connected": False, "chatbot_mode": "local-guided", "message": "Supabase is configured but the database or storage check failed. Verify .env, schema, grants, and bucket."}


@app.post("/api/upload")
async def upload(file: UploadFile = File(...)):
    name = (file.filename or "dataset").replace("\\", "/").rsplit("/", 1)[-1]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in {"csv", "xlsx"}:
        raise HTTPException(400, "Upload a .csv or .xlsx file.")
    try:
        raw = await file.read(MAX_UPLOAD_BYTES + 1)
    finally:
        await file.close()
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File exceeds the 15 MB upload limit.")
    try:
        df, ingestion = ingest(raw, ext, MAX_ROWS, MAX_COLUMNS)
    except IngestionError as exc:
        raise HTTPException(400, str(exc)) from exc
    if df.empty and len(df.columns) == 0:
        raise HTTPException(400, "The uploaded file has no tabular data.")
    if len(df) > MAX_ROWS or len(df.columns) > MAX_COLUMNS:
        raise HTTPException(413, "Dataset limit is 100,000 rows and 200 columns.")
    # Normalize labels once and resolve collisions deterministically.
    labels, seen = [], set()
    for i, col in enumerate(df.columns):
        label = str(col).strip() or f"column_{i + 1}"
        base, candidate, n = label, label, 2
        while candidate in seen:
            candidate, n = f"{base}_{n}", n + 1
        labels.append(candidate); seen.add(candidate)
    ingestion["column_labels"] = [{"source": str(old), "imported": new} for old, new in zip(df.columns, labels)]
    df.columns = labels
    if len(DATASETS) >= 20:
        DATASETS.pop(next(iter(DATASETS)))
    key = str(uuid.uuid4())
    dataset_profile = profile(df)
    dataset_profile["ingestion"] = ingestion
    try:
        manifest = WORKSPACE.create(key, name, file.content_type or "application/octet-stream",
                                    raw, df, dataset_profile)
    except (OSError, ValueError) as exc:
        log_event("upload_failed", key, error_code="WORKSPACE_WRITE")
        raise HTTPException(503, "The local workspace could not preserve this upload.") from exc
    warning = None
    if STORE:
        try:
            STORE.save_original(key, name, file.content_type or "application/octet-stream", raw, dataset_profile)
        except Exception as exc:
            log_event("cloud_upload_failed", key, error_code="SUPABASE_SAVE")
            warning = "Upload is saved locally. Supabase could not save a copy; check its configuration."
    DATASETS[key] = {"original": df.copy(deep=True), "cleaned": None, "name": name,
                     "profile": dataset_profile, "created_at": manifest.created_at, "_persisted": True}
    log_event("upload_completed", key, stage="ingest", status="complete", rows=len(df), columns=len(df.columns))
    return {"dataset_id": key, "filename": name, "profile": dataset_profile, "preview": records(df),
            "persistence_warning": warning, "agent_mode": "mock"}


class CleanOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    planner_mode: Literal["deterministic", "openai"] = "deterministic"
    workflow_mode: Literal["automatic", "confirmation"] = "automatic"
    confirmed_plan_hash: str | None = None
    reviewed_columns: list[str] = Field(default_factory=list, max_length=200)
    column_rules: list[ColumnRule] = Field(default_factory=list, max_length=200)
    date_order: Literal["reject", "DMY", "MDY"] = "reject"
    phone_region: Literal["IN", "US", "GB"] | None = None
    email_lowercase_local: bool = False
    dataset_id: str
    goal: str = Field(default="", max_length=500)
    target_date_format: str = "YYYY-MM-DD"
    remove_duplicates: bool = True
    trim_text: bool = True
    normalize_dates: bool = True
    convert_numeric: bool = True
    normalize_identifiers: bool = True
    normalize_categories: bool = True
    normalize_missing_values: bool = True
    winsorize_outliers: bool = False
    missing_strategy: str = "keep"



def _report_profile(value: dict[str, Any]) -> dict[str, Any]:
    """Return report metrics without example cell values."""
    return {key: item for key, item in value.items() if key != "numeric_summary"} | {
        "column_profile": [{k: v for k, v in column.items() if k != "samples"}
                           for column in value.get("column_profile", [])],
        "numeric_summary": [{k: v for k, v in summary.items() if k != "histogram"}
                            for summary in value.get("numeric_summary", [])],
    }


def _persist_clean_result(dataset_id: str, state: dict[str, Any], report: dict[str, Any]):
    cleaned_bytes = state["cleaned"].to_csv(index=False).encode("utf-8-sig")
    STORE.save_result(dataset_id, state["name"], cleaned_bytes, report["result_profile"],
                      report["trace"], report["actions"], report["duration_ms"],
                      report["annotations"], report["options"], report["completed_at"])


def _execute_clean(options: CleanOptions, on_trace=None, *, persist: bool = True):
    # Single-process local deployment: reject overlapping writes to the same run.
    with ACTIVE_RUNS_LOCK:
        if options.dataset_id in ACTIVE_RUNS:
            raise HTTPException(409, "This dataset is already processing. Wait for its current run to finish.")
        ACTIVE_RUNS.add(options.dataset_id)
    try:
        return _execute_clean_locked(options, on_trace, persist=persist)
    finally:
        with ACTIVE_RUNS_LOCK:
            ACTIVE_RUNS.discard(options.dataset_id)


def _execute_clean_locked(options: CleanOptions, on_trace=None, *, persist: bool = True):
    state = _dataset_state(options.dataset_id)
    if not state:
        raise HTTPException(404, "Dataset not found in local storage. Upload it again.")
    approved_plan = None
    planning = None
    if options.planner_mode == "openai":
        from backend.workbench import plan_digest, ensure_annotation_review
        ensure_annotation_review(state, options)
        proposal = state.get("llm_plan")
        if not proposal or not options.confirmed_plan_hash or proposal["token"] != options.confirmed_plan_hash or proposal["digest"] != plan_digest(options):
            raise HTTPException(409, "Generate and approve the current LLM plan before execution.")
        approved_plan = proposal["operations"]
        planning = {**proposal["metadata"], "plan_id": proposal["token"],
                    "approved_operations": [{"operation": name, "parameters": params} for name, params in approved_plan]}
    elif options.workflow_mode == "confirmation":
        from backend.workbench import plan_digest, ensure_annotation_review
        ensure_annotation_review(state, options)
        digest = plan_digest(options)
        if not options.confirmed_plan_hash or options.confirmed_plan_hash != state.get("plan_hash") or options.confirmed_plan_hash != digest:
            raise HTTPException(409, "Review the current plan before confirming execution.")
    started = time.perf_counter()
    log_event("cleaning_started", options.dataset_id, stage="workflow", status="running")
    try:
        result = run_workflow(state["original"], {**options.model_dump(),
            "annotation_sample_size": SETTINGS.annotation_sample_size,
            "review_threshold": SETTINGS.review_threshold, "_approved_plan": approved_plan}, on_trace=on_trace)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(422, str(exc)) from exc
    result_profile = profile(result["dataframe"])
    completed_at = pd.Timestamp.utcnow().isoformat()
    report = {
        "id": options.dataset_id, "original_filename": state["name"], "status": "cleaned",
        "created_at": state.get("created_at"), "completed_at": completed_at,
        "options": options.model_dump(exclude={"dataset_id", "confirmed_plan_hash"}),
        "actions": result["actions"], "trace": result["trace"], "annotations": result["annotations"],
        "duration_ms": result["duration_ms"],
        "agent_mode": "llm-assisted" if planning else "mock", "usage": planning or MockLLM().usage().model_dump(),
        "planning": planning,
        "column_audit": result["column_audit"],
        "workflow_engine": result["engine"], "stage_timings": result["stage_timings"],
        "comparison": result["comparison"], "source_row_positions": result["source_row_positions"],
        "operation_results": result["operation_results"],
        "original_profile": _report_profile(state.get("profile") or profile(state["original"])), "result_profile": _report_profile(result_profile),
    }
    if state.get("_persisted"):
        try:
            WORKSPACE.save_result(options.dataset_id, result["dataframe"], report)
        except (OSError, ValueError, WorkspaceError) as exc:
            log_event("cleaning_save_failed", options.dataset_id, error_code="WORKSPACE_WRITE")
            raise HTTPException(503, "Could not save the cleaned snapshot. The previous result and original are preserved.") from exc
    state["cleaned"] = result["dataframe"]
    state["report"] = report
    state.pop("llm_plan", None)
    log_event("cleaning_completed", options.dataset_id, stage="workflow", status="complete",
              duration_ms=round((time.perf_counter()-started)*1000, 2), rows=len(result["dataframe"]))
    persistence_warning = None
    if STORE and persist:
        try:
            _persist_clean_result(options.dataset_id, state, report)
        except Exception as exc:
            # Keep this run usable even when Supabase is temporarily unavailable or
            # its schema is behind. The cleaned frame remains in this process for
            # preview and export; tell the UI that persistence needs attention.
            persistence_warning = "Cleaned data and its report are saved locally and ready to download. Supabase could not save a copy; check its connection and schema."
    before_findings = result["before_findings"]
    after_findings = result["after_findings"]
    cleaning_summary = {
        "rows_before": before_findings["rows"], "rows_after": after_findings["rows"],
        "duplicate_rows_removed": result["duplicate_rows_removed"],
        "missing_cells_before": before_findings["missing_cells"],
        "missing_cells_after": after_findings["missing_cells"],
        "whitespace_cells_before": before_findings["whitespace_cells"],
        "whitespace_cells_after": after_findings["whitespace_cells"],
        "blank_markers_normalized": max(0, before_findings["blank_markers"] - after_findings["blank_markers"]),
    }
    return {"profile": result_profile, "preview": records(result["dataframe"]),
            "trace": result["trace"], "actions": result["actions"],
            "annotations": result["annotations"], "column_audit": result["column_audit"], "duration_ms": result["duration_ms"], "report": report,
            "cleaning_summary": cleaning_summary, "persistence_warning": persistence_warning}


@app.post("/api/clean")
def clean(options: CleanOptions):
    return _execute_clean(options)


@app.post("/api/clean/stream")
def clean_stream(options: CleanOptions):
    events: queue.Queue = queue.Queue()
    sentinel = object()

    def publish(event):
        events.put({"type": "trace", "trace": event})

    def worker():
        try:
            result = _execute_clean(options, on_trace=publish, persist=False)
            # Send the cleaned dataset to the browser before waiting on Supabase.
            # Cloud storage is slower and must not block preview/export availability.
            events.put({"type": "result", "result": result})
            if STORE:
                try:
                    _persist_clean_result(options.dataset_id, {"name": result["report"]["original_filename"], "cleaned": WORKSPACE.load(options.dataset_id)["cleaned"]}, result["report"])
                except Exception:
                    events.put({"type": "warning", "message": "The cleaned result and report are saved locally. Supabase could not save a copy; check the database/storage connection."})
        except HTTPException as exc:
            events.put({"type": "error", "message": str(exc.detail), "status": exc.status_code})
        except Exception as exc:
            log_event("cleaning_failed", options.dataset_id, error_code="WORKFLOW_FAILURE")
            events.put({"type": "error", "message": "Cleaning could not finish. Your source is preserved; check the server log error code.", "status": 500})
        finally:
            events.put(sentinel)

    events.put({"type": "trace", "trace": {"agent": "DataAgent", "status": "started",
                "message": "Starting the profiling and cleaning workflow…"}})
    threading.Thread(target=worker, daemon=True).start()

    def event_stream():
        while True:
            try:
                event = events.get(timeout=15)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if event is sentinel:
                yield "data: {\"type\":\"done\"}\n\n"
                break
            yield "data: " + json.dumps(event, ensure_ascii=False, default=str) + "\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@app.get("/api/jobs")
def list_jobs():
    jobs = WORKSPACE.list_jobs()
    warning = None
    if STORE:
        try:
            local_ids = {job["id"] for job in jobs}
            jobs.extend(job for job in STORE.list_jobs() if job["id"] not in local_ids)
        except Exception:
            warning = "Supabase history is unavailable; showing locally saved runs."
            log_event("cloud_history_failed", error_code="SUPABASE_READ")
    saved_ids = {job["id"] for job in jobs}
    for dataset_id, state in reversed(list(DATASETS.items())):
        if dataset_id in saved_ids:
            continue
        p = state["cleaned"]
        jobs.append({"id": dataset_id, "created_at": state.get("created_at", ""),
                     "status": "cleaned" if p is not None else "uploaded",
                     "original_filename": state["name"], "row_count": len(p) if p is not None else state["profile"]["rows"],
                     "column_count": len(p.columns) if p is not None else state["profile"]["columns"]})
    jobs.sort(key=lambda job: job.get("created_at") or "", reverse=True)
    return {"jobs": jobs[:25], "persistence_warning": warning}


@app.get("/api/jobs/{job_id}")
def get_job_report(job_id: str):
    state = _dataset_state(job_id)
    if state and state.get("report"):
        return {"report": state["report"]}
    if state:
        return {"report": {"id": job_id, "original_filename": state["name"], "status": "uploaded",
                               "created_at": state.get("created_at"), "actions": [], "trace": [],
                               "original_profile": _report_profile(state.get("profile") or profile(state["original"])), "result_profile": None}}
    if not STORE:
        raise HTTPException(404, "Job report was not found in local storage.")
    try:
        row = STORE.get_job(job_id)
    except Exception as exc:
        raise HTTPException(503, "Supabase could not load this job report.") from exc
    if not row:
        raise HTTPException(404, "Job report not found.")
    original_profile = row.get("original_profile") or {}
    result_profile = row.get("result_profile")
    saved_trace = row.get("trace") or []
    metadata = next((item for item in reversed(saved_trace)
                     if item.get("agent") == "__report_metadata__"), {})
    visible_trace = [item for item in saved_trace if item.get("agent") != "__report_metadata__"]
    report = {"id": row.get("id"), "original_filename": row.get("original_filename"),
              "status": row.get("status"), "created_at": row.get("created_at"),
              "completed_at": row.get("completed_at") or metadata.get("completed_at"),
              "duration_ms": row.get("duration_ms"),
              "options": row.get("options") or metadata.get("options") or {}, "actions": row.get("actions") or [],
              "trace": visible_trace, "column_audit": [column for event in visible_trace for column in event.get("column_results", [])], "annotations": row.get("annotations") or [],
              "original_profile": _report_profile(original_profile) if original_profile else {},
              "result_profile": _report_profile(result_profile) if result_profile else None}
    return {"report": report}

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1200)
    profile_summary: dict[str, Any] = Field(default_factory=dict)


@app.post("/api/chat")
def chat(request: ChatRequest):
    """Local rule-based project helper. It never sends user prompts or data to a remote model."""
    text = request.message.casefold()
    profile_data = request.profile_summary
    rows, columns = profile_data.get("rows"), profile_data.get("columns")
    context = (f"Your current file has {rows} rows and {columns} columns, {profile_data.get('missing_cells', 0)} missing cells, "
               f"and {profile_data.get('duplicate_rows', 0)} exact duplicate rows.") if rows is not None else "Upload a file to get advice based on its profile."
    suggested = None
    if any(word in text for word in ("what is this", "project", "explain", "purpose", "viva", "presentation")):
        reply = ("AI Agent Clean 1.0 is a data-preparation project. It profiles a CSV/XLSX file, annotates columns, plans approved "
                 "cleaning functions, validates each step, shows live agent activity, and lets you export the result. Its cleaning "
                 "pipeline is deterministic: it does not ask an LLM to write or execute code. " + context)
    elif any(word in text for word in ("upload", "file", "csv", "excel", "xlsx", "data")) and rows is None:
        reply = "Yes. Upload a CSV or XLSX file (up to 15 MB, 100,000 rows and 200 columns). XLSX reads the first worksheet. The app shows a preview and profile before you choose cleaning options."
    elif any(word in text for word in ("supabase", "database", "connected", "storage", "terminal")):
        reply = "In VS Code's terminal, run: Invoke-RestMethod http://127.0.0.1:8000/api/health | Format-List. A working connection reports persistence=supabase, database_connected=True, and storage_connected=True. " + context
    elif any(word in text for word in ("missing", "empty", "null")):
        reply = context + " Choose Keep, Drop rows, or Fill numeric values with their median. Median filling affects numeric columns only. Review the before/after preview."
        if "median" in text: suggested = "fill missing numeric values with the median"
        elif "drop" in text: suggested = "drop rows with missing values"
    elif "duplicate" in text or "repeat" in text:
        reply = context + " Remove duplicate rows to keep the first exact copy. Similar-but-not-identical rows are not merged."
        suggested = "remove duplicates"
    elif "date" in text:
        reply = "The date operation standardizes recognizable date/time columns to the selected format and preserves unparseable values. Review ambiguous dates before exporting. " + context
        suggested = "standardize dates"
    elif "outlier" in text:
        reply = "Outlier capping uses the 1.5×IQR rule on numeric columns. It is optional; compare the before/after distribution before using it. " + context
        suggested = "cap outliers"
    elif "trim" in text or "space" in text or "whitespace" in text:
        reply = "Trim whitespace removes leading/trailing spaces in text fields. It does not rewrite names or addresses. " + context
        suggested = "trim whitespace"
    elif any(word in text for word in ("safe", "privacy", "private", "secure")):
        reply = "The project processes data on your local backend. If Supabase is configured, original uploads and cleaned files are saved in your private project bucket. The app's browser UI sends profile counts/types to its local API; this guided chat does not contact an external AI service."
    else:
        reply = "I can explain the project, upload limits, profile/quality score, missing values, duplicates, dates, outliers, exports, or how to check Supabase. Ask me about one of those. " + context
    return {"reply": reply, "suggested_goal": suggested, "mode": "local-guided", "external_ai_used": False}


@app.post("/api/benchmark")
def benchmark():
    from backend.benchmark import run_benchmark
    try:
        return run_benchmark()
    except Exception as exc:
        raise HTTPException(502, f"Benchmark failed: {str(exc)[:180]}") from exc


def prepare_ml_frame(frame: pd.DataFrame) -> pd.DataFrame:
    """Create an optional model matrix with median imputation, scaling, and categorical one-hot encoding."""
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    annotations = {a["column"]: a["type"] for a in __import__("backend.workflow", fromlist=["annotate_columns"]).annotate_columns(frame)}
    numeric = list(frame.select_dtypes(include=[np.number]).columns)
    categorical = [c for c in frame.columns if annotations.get(str(c)) == "category candidate" or
                   (pd.api.types.is_object_dtype(frame[c]) and frame[c].nunique(dropna=True) <= max(2, int(len(frame) * .2)) and frame[c].nunique(dropna=True) <= 100)]
    if not numeric and not categorical:
        raise HTTPException(422, "No numeric or low-cardinality categorical columns are available for ML-ready export.")
    transformers = []
    if numeric:
        transformers.append(("numeric", Pipeline([("impute", SimpleImputer(strategy="median", keep_empty_features=True)), ("scale", StandardScaler())]), numeric))
    if categorical:
        transformers.append(("categorical", Pipeline([("impute", SimpleImputer(strategy="most_frequent", keep_empty_features=True)), ("encode", OneHotEncoder(handle_unknown="ignore", sparse_output=False))]), categorical))
    transformer = ColumnTransformer(transformers, remainder="drop", verbose_feature_names_out=True)
    matrix = transformer.fit_transform(frame)
    names = transformer.get_feature_names_out()
    return pd.DataFrame(matrix, columns=names, index=frame.index)


@app.get("/api/export/{dataset_id}")
def export(dataset_id: str, format: str = "csv"):
    state = _dataset_state(dataset_id)
    stored_csv = None
    if not state or state["cleaned"] is None:
        if not STORE:
            raise HTTPException(404, "Clean the dataset before exporting.")
        try:
            job = STORE.get_job(dataset_id)
            if not job or not job.get("cleaned_storage_path"):
                raise HTTPException(404, "No cleaned result is stored for this job.")
            stored_csv = STORE.download(job["cleaned_storage_path"])
            if format == "csv":
                filename = re.sub(r"[^A-Za-z0-9._-]+", "_", job["original_filename"].rsplit(".", 1)[0]).strip("._") or "dataset"
                return StreamingResponse(io.BytesIO(stored_csv), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{filename}_cleaned.csv"'})
            df = pd.read_csv(io.BytesIO(stored_csv))
            stem = job["original_filename"].rsplit(".", 1)[0]
        except HTTPException:
            raise
        except Exception as exc:
            raise HTTPException(503, "Supabase could not retrieve this cleaned result.") from exc
    else:
        df = state["cleaned"]
        stem = state["name"].rsplit(".", 1)[0]
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "dataset"
    if format == "ml_csv":
        df = prepare_ml_frame(df)
        data, media, filename = df.to_csv(index=False).encode("utf-8-sig"), "text/csv", f"{stem}_ml_ready.csv"
    elif format == "csv":
        data, media, filename = df.to_csv(index=False).encode("utf-8-sig"), "text/csv", f"{stem}_cleaned.csv"
    elif format == "xlsx":
        output = io.BytesIO(); df.to_excel(output, index=False, engine="openpyxl")
        data, media, filename = output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", f"{stem}_cleaned.xlsx"
    else:
        raise HTTPException(400, "Export format must be csv, xlsx, or ml_csv.")
    return StreamingResponse(io.BytesIO(data), media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})


from backend.workbench import router as workbench_router
app.include_router(workbench_router)

app.mount("/", StaticFiles(directory=str(PROJECT_ROOT / "frontend"), html=True), name="frontend")

