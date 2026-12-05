"""Explicit, offline LangGraph workflow over approved transformation functions.

Candidates are committed only by the verifier. No model code is executed.
Graph state is in memory; saved reports are durable, graph resume is not yet supported.
"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, TypedDict

import pandas as pd
from langgraph.graph import StateGraph, START, END
from langsmith import tracing_context
from pydantic import BaseModel, ConfigDict, Field


class PlannedOperation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: str
    parameters: dict[str, Any]


class ProcessingPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = 1
    operations: list[PlannedOperation] = Field(max_length=20)


class GraphState(TypedDict, total=False):
    frame: Any
    annotations: list
    before: dict
    after: dict
    plan: list
    cursor: int
    attempt: int
    candidate: Any
    message: str
    audits: list
    error: str | None
    source_rows: list[int]
    actions: list
    column_audit: list
    operations: list
    duplicates_removed: int


def changed_mask(before: pd.Series, after: pd.Series) -> pd.Series:
    """Compare displayed values and missingness without treating empty text as null."""
    left = before.reset_index(drop=True)
    right = after.reset_index(drop=True)
    return (left.isna() != right.isna()) | (
        left.astype("string").fillna("") != right.astype("string").fillna(""))


def compare_frames(source: pd.DataFrame, result: pd.DataFrame, source_rows: list[int]) -> dict:
    """O(rows) temporary space per column, including after row removal."""
    columns = []
    changed_rows = pd.Series(False, index=range(len(result)))
    for name in source.columns:
        before = source[name].iloc[source_rows].reset_index(drop=True)
        after = result[name].reset_index(drop=True)
        mask = changed_mask(before, after)
        changed_rows |= mask
        columns.append({"column": str(name), "changed_cells": int(mask.sum()),
                        "dtype_before": str(source[name].dtype), "dtype_after": str(result[name].dtype),
                        "type_changed": str(source[name].dtype) != str(result[name].dtype)})
    return {"changed_cells": sum(c["changed_cells"] for c in columns),
            "changed_rows": int(changed_rows.sum()), "rows_removed": len(source)-len(result),
            "type_changed_columns": sum(c["type_changed"] for c in columns), "columns": columns,
            "definition": "Final displayed values and missingness compared with original surviving rows. Type conversions are reported separately; removed rows are not counted as changed cells."}


def run_graph(original, config, on_trace=None):
    from backend import workflow as w
    started = time.perf_counter()
    trace, timings = [], []

    def emit(agent, status, message, **extra):
        event = {"agent": agent, "status": status, "message": message,
                 "timestamp": datetime.now(timezone.utc).isoformat(), **extra}
        # Keep report compatibility: running events stream live, terminal events persist.
        if status != "running":
            trace.append(event)
        if on_trace:
            on_trace(event)

    def node(name, agent, fn):
        def measured(state):
            tick = time.perf_counter()
            emit(agent, "running", "Processing " + name.replace("_", " ") + ".", stage=name)
            try:
                updates, message, details = fn(state)
            except Exception as exc:
                duration = round((time.perf_counter()-tick)*1000, 2)
                emit(agent, "failed", "Stage stopped safely ("+type(exc).__name__+").",
                     stage=name, duration_ms=duration)
                raise
            duration = round((time.perf_counter()-tick)*1000, 2)
            status = details.pop("status", "complete")
            timings.append({"stage": name, "agent": agent, "duration_ms": duration, "status": status})
            emit(agent, status, message, stage=name, duration_ms=duration, **details)
            return updates
        return measured

    def profiler(s):
        findings = w._data_findings(original, [])
        return {"before": findings}, f"Profiled {len(original):,} rows; {findings['missing_cells']} missing cells and {findings['duplicate_rows']} duplicates.", {"findings": findings}

    def annotator(s):
        annotations = w.annotate_columns(original, config.get("annotation_sample_size", 12), config.get("review_threshold", .8))
        before = {**s["before"], "annotated_columns": len(annotations)}
        return {"annotations": annotations, "before": before}, f"Mock mode: classified {len(annotations)} columns using deterministic evidence; no LLM calls.", {"annotations": annotations}

    def planner(s):
        if config.get("_approved_plan") is not None:
            plan = w.validate_plan(config["_approved_plan"], list(original.columns))
            return {"plan": plan}, "Loaded the user-approved LLM proposal for registry execution.", {"operations": [name for name, _ in plan]}
        if config.get("missing_strategy", "keep") not in {"keep", "drop_rows", "fill_numeric_median"}:
            raise ValueError("Unsupported missing-value strategy.")
        effective = w._goal_hints(str(config.get("goal", ""))[:500], config)
        effective["date_columns"] = [a["column"] for a in s["annotations"] if a["type"] == "date candidate"]
        plan = ProcessingPlan(operations=[PlannedOperation(operation=n, parameters=p) for n,p in w.build_plan(effective)])
        return {"plan": [(o.operation,o.parameters) for o in plan.operations]}, f"Prepared {len(plan.operations)} structured operations from your settings.", {"operations": [o.operation for o in plan.operations]}

    def programmer(s):
        plan = w.validate_plan(s["plan"], list(original.columns))
        return {"plan": plan}, "Validated every operation and argument against the approved function registry before execution.", {}

    def executor(s):
        operation, parameters = s["plan"][s["cursor"]]
        attempt = s["attempt"] + 1
        try:
            output = w.FUNCTION_REGISTRY[operation](s["frame"].copy(deep=True), parameters)
            candidate, message = output[:2]
            audits = output[2] if len(output) == 3 else []
            return {"candidate": candidate, "message": message, "audits": audits, "attempt": attempt, "error": None}, "Candidate prepared; awaiting independent verification.", {"operation": operation, "attempt": attempt}
        except Exception as exc:
            return {"candidate": None, "attempt": attempt, "error": type(exc).__name__}, "Operation could not prepare a candidate; original working state retained.", {"operation": operation, "attempt": attempt, "status": "warning"}

    def verifier(s):
        operation, parameters = s["plan"][s["cursor"]]
        if s.get("error"):
            return {}, "Candidate unavailable; routing to bounded recovery.", {"status": "warning", "operation": operation}
        try:
            before, candidate = s["frame"], s["candidate"]
            w._validate_result(candidate, list(original.columns), len(before))
            keep = pd.Series(True, index=range(len(before)))
            row_operation = operation == "remove_duplicates" or (operation == "handle_missing" and parameters.get("missing_strategy") == "drop_rows")
            if row_operation:
                keep = (~before.duplicated() if operation == "remove_duplicates" else before.notna().all(axis=1)).reset_index(drop=True)
                expected = before.iloc[keep.to_numpy()].reset_index(drop=True)
                if not candidate.reset_index(drop=True).equals(expected):
                    raise ValueError("Row removal changed surviving data or removed unexpected rows.")
            elif len(candidate) != len(before) or not candidate.index.equals(before.index):
                raise ValueError("Standardization must preserve row alignment.")
            source_rows = [r for r,k in zip(s["source_rows"], keep) if k]
            changes = compare_frames(before, candidate, [i for i,k in enumerate(keep) if k])
            # Audit positions refer to the operation input; retain source positions too.
            for audit in s["audits"]:
                for warning in audit.get("warnings", []):
                    warning["source_row_positions"] = [s["source_rows"][i] for i in warning["row_positions"] if 0 <= i < len(s["source_rows"])]
            record = {"operation": operation, "attempts": s["attempt"], "rows_before": len(before), "rows_after": len(candidate),
                      "changed_cells": changes["changed_cells"], "type_changed_columns": changes["type_changed_columns"]}
            updates = {"frame": candidate, "candidate": None, "source_rows": source_rows,
                       "actions": [*s["actions"],s["message"]], "column_audit": [*s["column_audit"],*s["audits"]],
                       "operations": [*s["operations"],record], "cursor": s["cursor"]+1, "attempt": 0, "error": None,
                       "duplicates_removed": s["duplicates_removed"]+(len(before)-len(candidate) if operation=="remove_duplicates" else 0)}
            return updates, f"Verified and committed {operation}: {changes['changed_cells']} changed values, {len(before)-len(candidate)} removed rows.", {"operation": operation, "attempt": s["attempt"]}
        except Exception as exc:
            return {"candidate": None, "error": type(exc).__name__}, "Verification rejected the candidate. Previous working data is preserved.", {"operation": operation, "status": "warning"}

    def recovery(s):
        operation = s["plan"][s["cursor"]][0]
        if s["attempt"] >= w.MAX_ATTEMPTS:
            raise RuntimeError(f"Approved operation '{operation}' failed after bounded retry.")
        return {}, "Retrying the approved operation from its last verified input; no failed changes were committed.", {"status": "retry", "operation": operation, "attempt": s["attempt"]+1}

    def finalize(s):
        findings = w._data_findings(s["frame"], s["annotations"])
        return {"after": findings}, f"Verified {len(s['frame']):,} output rows. Original data is preserved.", {"findings": findings}

    graph = StateGraph(GraphState)
    for name, agent, fn in [("profile","Data Profiler",profiler),("annotate","Column-type Annotator",annotator),
                            ("plan","Cleaning Planner",planner),("compile","Approved-function Programmer",programmer),
                            ("execute","Code Executor",executor),("verify","Operation Verifier",verifier),
                            ("recover","Recovery Controller",recovery),("finalize","Quality Validator",finalize)]:
        graph.add_node(name,node(name,agent,fn))
    graph.add_edge(START,"profile")
    graph.add_edge("profile","annotate")
    graph.add_edge("annotate","plan")
    graph.add_edge("plan","compile")
    def next_operation(s):
        return "execute" if s["cursor"] < len(s["plan"]) else "finalize"
    graph.add_conditional_edges("compile",next_operation,{"execute":"execute","finalize":"finalize"})
    graph.add_edge("execute","verify")
    graph.add_conditional_edges("verify",lambda s: "recover" if s.get("error") else next_operation(s),
                                {"recover":"recover","execute":"execute","finalize":"finalize"})
    graph.add_edge("recover","execute")
    graph.add_edge("finalize",END)
    # Disable external LangSmith tracing: dataset state must stay local in mock mode.
    with tracing_context(enabled=False):
        output = graph.compile().invoke({"frame": original.copy(deep=True), "cursor": 0, "attempt": 0,
            "source_rows": list(range(len(original))), "actions": [], "column_audit": [], "operations": [],
            "duplicates_removed": 0}, {"recursion_limit": 150})
    comparison = compare_frames(original, output["frame"], output["source_rows"])
    return {"dataframe": output["frame"], "trace": trace, "actions": output["actions"] or ["No changes were needed."],
            "annotations": output["annotations"], "before_findings": output["before"], "after_findings": output["after"],
            "column_audit": output["column_audit"], "duplicate_rows_removed": output["duplicates_removed"],
            "source_row_positions": output["source_rows"], "comparison": comparison,
            "operation_results": output["operations"], "stage_timings": timings,
            "engine": "langgraph", "duration_ms": round((time.perf_counter()-started)*1000,2)}
