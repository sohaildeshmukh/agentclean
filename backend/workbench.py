"""Read-only workbench views over preserved run data and an explicit plan preview."""
import hashlib
import html
import json
import math
from typing import Any
import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from backend.workflow import annotate_columns, build_plan, validate_plan, _goal_hints

router = APIRouter(prefix="/api")


def api_module():
    from backend import main
    return main


def state_for(run_id):
    state = api_module()._dataset_state(run_id)
    if state is None:
        raise HTTPException(404, "This dataset is not available in local storage.")
    return state


def ensure_annotation_review(state, options):
    api = api_module()
    annotations = annotate_columns(state["original"], api.SETTINGS.annotation_sample_size, api.SETTINGS.review_threshold)
    columns = set(state["original"].columns)
    if not set(options.reviewed_columns).issubset(columns):
        raise HTTPException(400, "Review acknowledgment contains an unknown column.")
    required = {a["column"] for a in annotations if a["needs_review"]}
    if options.workflow_mode == "confirmation" and required - set(options.reviewed_columns):
        raise HTTPException(409, "Review uncertain column types and acknowledge them before preparing the plan.")

def plan_digest(options):
    return hashlib.sha256(json.dumps(options.model_dump(exclude={"confirmed_plan_hash"}), sort_keys=True).encode()).hexdigest()


@router.get("/workspace")
def workspace_summary():
    api = api_module()
    history = api.list_jobs()
    runs = []
    for job in history["jobs"]:
        try:
            manifest = api.WORKSPACE.manifest(job["id"])
        except (ValueError, RuntimeError):
            manifest = None
        report = manifest.report if manifest else None
        original = manifest.original_profile if manifest else {}
        result = (report or {}).get("result_profile") or {}
        issues = sum(item["statistics"]["invalid"] for item in (report or {}).get("column_audit", [])) if report else None
        runs.append({**job, "quality_score": result.get("quality_score", original.get("quality_score")),
                     "quality_before": original.get("quality_score"), "unresolved": issues,
                     "updated_at": (report or {}).get("completed_at") or job.get("created_at"),
                     "storage": "Local + optional Supabase copy" if manifest else "Supabase",
                     "display_status": "Needs review" if issues else "Completed" if job["status"]=="cleaned" else "Draft"})
    changes = [job["quality_score"] - job["quality_before"] for job in runs
               if job["status"] == "cleaned" and job["quality_score"] is not None and job["quality_before"] is not None]
    known_issues = [job["unresolved"] for job in runs if job["unresolved"] is not None]
    return {"runs": runs, "scope": "Most recent 25 saved runs", "warning": history.get("persistence_warning"),
            "metrics": {"runs": len(runs), "datasets": len(runs),
                        "average_improvement": round(sum(changes)/len(changes), 2) if changes else None,
                        "unresolved": sum(known_issues) if known_issues else None,
                        "evaluated_runs": len(changes)}}


@router.get("/datasets/{run_id}")
def dataset_detail(run_id: str):
    api = api_module()
    state = state_for(run_id)
    original = state["original"]
    cleaned = state["cleaned"]
    return {"id": run_id, "filename": state["name"], "created_at": state.get("created_at"),
            "original_profile": {**api.profile(original), "ingestion": state.get("profile", {}).get("ingestion")},
            "cleaned_profile": api.profile(cleaned) if cleaned is not None else None,
            "annotations": annotate_columns(original, api.SETTINGS.annotation_sample_size, api.SETTINGS.review_threshold), "report": state.get("report"),
            "original_available": state.get("_persisted", False),
            "status": "cleaned" if cleaned is not None else "uploaded"}


@router.get("/datasets/{run_id}/original")
def original_download(run_id: str):
    api = api_module()
    state = state_for(run_id)
    manifest = api.WORKSPACE.manifest(run_id)
    if manifest is None:
        raise HTTPException(404, "The original uploaded bytes are not stored for this older run.")
    path = api.WORKSPACE._path(run_id, "source." + manifest.source_extension)
    if not path.is_file():
        raise HTTPException(404, "Original file is unavailable.")
    return FileResponse(path, filename="original." + manifest.source_extension,
                        media_type=manifest.content_type)


@router.post("/datasets/{run_id}/plan")
def preview_plan(run_id: str, payload: dict[str, Any]):
    api = api_module()
    state = state_for(run_id)
    from backend.llm_planner import generate_plan, PlannerError
    import secrets
    import copy
    with api.ACTIVE_RUNS_LOCK:
        if run_id in api.ACTIVE_RUNS:
            raise HTTPException(409, "This dataset is processing or preparing another plan.")
        api.ACTIVE_RUNS.add(run_id)
    try:
        options = api.CleanOptions.model_validate({**payload, "dataset_id": run_id})
        ensure_annotation_review(state, options)
        state.pop("llm_plan", None)
        state.pop("plan_hash", None)
        if options.planner_mode == "openai":
            plan, metadata = generate_plan(state["original"], options)
            token = secrets.token_hex(32)
            state["llm_plan"] = {"token": token, "digest": plan_digest(options),
                                 "operations": copy.deepcopy(plan), "metadata": metadata}
        else:
            effective = _goal_hints(options.goal, options.model_dump())
            effective["date_columns"] = [a["column"] for a in annotate_columns(state["original"], api.SETTINGS.annotation_sample_size, api.SETTINGS.review_threshold) if a["type"]=="date candidate"]
            plan = validate_plan(build_plan(effective), list(state["original"].columns))
            token = plan_digest(options)
            state["plan_hash"] = token
            metadata = None
    except PlannerError as exc:
        raise HTTPException(502, str(exc)) from None
    except ValueError:
        raise HTTPException(400, "The plan contains invalid or conflicting settings. Check date order and column rules.") from None
    finally:
        with api.ACTIVE_RUNS_LOCK:
            api.ACTIVE_RUNS.discard(run_id)
    return {"token": token, "operations": [
        {"operation": name, "parameters": parameters,
         "scope": "Selected columns" if name=="standardize_columns" else "Eligible columns / dataset",
         "risk": "Changes or removes data" if name in {"cap_outliers","handle_missing","remove_duplicates"} else "Formatting / validation",
         "preconditions": "Registered operation; validated arguments; preserved source",
         "validation": "Schema and row alignment checked",
         "reversible": "Original file retained; automatic undo unavailable"}
        for name, parameters in plan],
        "mode": options.planner_mode, "planning": metadata,
        "note": (metadata["explanation"] if metadata else "Rule-based plan from selected settings. Review the actual operations.")}


@router.get("/datasets/{run_id}/preview")
def preview(run_id: str, view: str="original", offset: int=Query(0,ge=0),
            limit: int=Query(25,ge=1,le=100), search: str=Query("",max_length=200),
            column: str="", issue: str="all", sort: str="", descending: bool=False):
    api = api_module()
    state = state_for(run_id)
    if view not in {"original","cleaned"} or issue not in {"all","changed","invalid"}:
        raise HTTPException(400, "Unsupported preview option.")
    source = state["original"]
    frame = source if view=="original" else state["cleaned"]
    if frame is None:
        raise HTTPException(409, "Run cleaning before requesting the cleaned preview.")
    mapping = (state.get("report") or {}).get("source_row_positions") if view=="cleaned" else None
    mapped = isinstance(mapping, list) and len(mapping)==len(frame) and all(type(i) is int and 0<=i<len(source) for i in mapping) and len(set(mapping))==len(mapping)
    aligned = mapped or (len(frame)==len(source) and frame.index.equals(source.index))
    source_positions = mapping if mapped else list(range(len(frame)))
    reference = source.iloc[source_positions].reset_index(drop=True) if aligned else None
    if issue != "all" and (view!="cleaned" or not aligned):
        raise HTTPException(400, "Cell comparison requires cleaned data with preserved row alignment.")
    if column and column not in frame.columns or sort and sort not in frame.columns:
        raise HTTPException(400, "Unknown column.")
    from backend.agent_graph import changed_mask
    changed = pd.DataFrame({col: changed_mask(reference[col], frame[col]) for col in frame.columns}) if view=="cleaned" and aligned else None
    source_to_output = {source_pos: pos for pos,source_pos in enumerate(source_positions)}
    flagged = {}
    for item in (state.get("report") or {}).get("column_audit", []):
        for warning in item["warnings"]:
            for position in warning.get("source_row_positions", warning["row_positions"]):
                output_position = source_to_output.get(position)
                if output_position is not None:
                    flagged.setdefault(output_position, set()).add(item["column"])
    selected = pd.Series(True, index=range(len(frame)))
    if search:
        cols = [column] if column else list(frame.columns)
        selected &= frame[cols].astype("string").fillna("").apply(
            lambda col: col.str.contains(search, case=False, regex=False)).any(axis=1).reset_index(drop=True)
    if issue=="changed":
        selected &= changed.any(axis=1).reset_index(drop=True)
    if issue=="invalid":
        selected &= pd.Series([i in flagged for i in range(len(frame))])
    positions = np.flatnonzero(selected.to_numpy()).tolist()
    if sort:
        positions.sort(key=lambda i: str(frame.iloc[i][sort]), reverse=descending)
    page = positions[offset:offset+limit]
    rows = []
    for i in page:
        current = api.records(frame.iloc[[i]], 1)[0]
        old = api.records(reference.iloc[[i]], 1)[0] if aligned else None
        rows.append({"position": i, "source_position": source_positions[i] if aligned else None, "values": current, "original": old,
                     "changed_columns": [str(col) for col in frame.columns if changed is not None and bool(changed.iloc[i][col])],
                     "invalid_columns": sorted(flagged.get(i, set())) if view=="cleaned" and aligned else []})
    return {"columns": [str(c) for c in frame.columns], "rows": rows, "total": len(positions),
            "offset": offset, "limit": limit, "aligned": aligned,
            "issue_scope": "Invalid filters show saved examples (up to 20 positions per issue), not every invalid cell."}


@router.get("/datasets/{run_id}/outliers")
def outlier_review(run_id: str, column: str):
    from backend.outlier_review import review_column
    from backend.workflow import _is_identifier_label

    state = state_for(run_id)
    source, cleaned = state["original"], state["cleaned"]
    if column not in source.columns:
        raise HTTPException(400, "Unknown column.")
    protected = _is_identifier_label(column.casefold())
    result = {"column": column, "original": review_column(source[column], protected=protected, original=True), "cleaned": None}
    if cleaned is not None:
        mapping = (state.get("report") or {}).get("source_row_positions")
        if not isinstance(mapping, list) or len(mapping) != len(cleaned) or not all(type(i) is int and 0 <= i < len(source) for i in mapping):
            mapping = None
        result["cleaned"] = review_column(cleaned[column], protected=protected, source_positions=mapping)
    return result


@router.get("/datasets/{run_id}/analysis")
def analysis(run_id: str, view: str="cleaned"):
    api = api_module()
    state = state_for(run_id)
    frame = state["cleaned"] if view=="cleaned" and state["cleaned"] is not None else state["original"]
    profile = api.profile(frame)
    numeric = frame.select_dtypes(include=[np.number]).iloc[:,:12].replace([np.inf,-np.inf],np.nan)
    corr = numeric.corr()
    relationships = [{"x": str(x), "y": str(y), "value": api.clean_scalar(corr.loc[y,x])}
                     for y in corr.columns for x in corr.columns]
    categories = []
    for col in frame.select_dtypes(include=["object","string","category"]).columns[:12]:
        values = frame[col].dropna().astype(str).value_counts()
        categories.append({"column": str(col), "unique": len(values),
            "high_cardinality": len(values)>50,
            "values": [{"name": str(name), "count": int(count)} for name,count in values.head(10).items()]})
    report = state.get("report") or {}
    insights = [{"title": "Missingness", "finding": f"{profile['missing_cells']} missing cells across {profile['columns']} columns.", "basis": "Counted from the selected dataset"},
                {"title": "Duplicate rows", "finding": f"{profile['duplicate_rows']} exact duplicate rows.", "basis": "Full-row comparison; no fuzzy entity matching"}]
    if profile["numeric_summary"]:
        top = max(profile["numeric_summary"],key=lambda item:item["outliers"])
        insights.append({"title": "Outlier review", "finding": f"{top['outliers']} IQR outliers in {top['name']}.",
                         "basis": "1.5 × IQR rule; statistical flags, not proven errors"})
    return {"profile": profile, "categories": categories, "correlations": relationships,
            "insights": insights, "column_audit": report.get("column_audit", []),
            "trace": report.get("trace", []), "duration_ms": report.get("duration_ms"),
            "view": "cleaned" if frame is state["cleaned"] else "original"}


@router.get("/reports/{run_id}/html")
def report_html(run_id: str):
    report = api_module().get_job_report(run_id)["report"]
    esc = lambda value: html.escape(str(value))
    sections = []
    for title,key in [("Dataset overview","original_profile"),("After processing","result_profile"),
                      ("Chosen settings","options"),("Column annotations","annotations"),
                      ("Transformation and validation log","column_audit"),("Agent activity","trace"),
                      ("Model usage","usage"),("Measured changes","comparison"),
                      ("Operation results","operation_results"),("Stage timings","stage_timings")]:
        sections.append("<section><h2>"+title+"</h2><pre>"+esc(json.dumps(report.get(key),indent=2,ensure_ascii=False))+"</pre></section>")
    content = "<!doctype html><html lang='en'><meta charset='utf-8'><title>AgentClean report</title><style>body{font:14px system-ui;color:#172033;max-width:1000px;margin:40px auto;padding:24px}h1,h2{color:#253466}pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f5f8;padding:20px;border:1px solid #dce2e9}section{break-inside:avoid}footer{margin-top:30px}</style><h1>AgentClean · Cleaning report</h1><p>"+esc(report["original_filename"])+"</p><p>Run "+esc(run_id)+" · "+esc(report["status"])+"</p>"+"".join(sections)+"<footer>Deterministic mock workflow. Quality scores are heuristics. Unresolved values require review. No general accuracy or LLM superiority claim is made. Charts and benchmark results are not included in this export.</footer></html>"
    return HTMLResponse(content,headers={"Content-Disposition":'attachment; filename="agentclean-report.html"'})


@router.get("/benchmark/config")
def benchmark_configuration():
    import os
    return {"model": os.getenv("OPENAI_MODEL") or None,
            "provider_configured": bool(os.getenv("OPENAI_API_KEY") and os.getenv("OPENAI_MODEL")),
            "dataset": "synthetic-known-ground-truth-v1", "ground_truth_version": "v1"}
