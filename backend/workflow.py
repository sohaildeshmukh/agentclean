"""Safe, deterministic role pipeline inspired by the CleanAgent paper."""
from __future__ import annotations

import re
import time
from typing import Any, Callable, Literal
from pydantic import BaseModel, ConfigDict, Field
from backend.cleaning_layer.base import ColumnRule
from backend.cleaning_layer.registry import clean_type, validate_arguments
from backend.cleaning_layer.standardizers import number

import numpy as np
import pandas as pd
from backend.outlier_review import iqr_bounds, flagged_mask

MAX_ROWS = 100_000
MAX_COLUMNS = 200
MAX_ATTEMPTS = 2
DATE_FORMATS = {
    "YYYY-MM-DD": "%Y-%m-%d",
    "MM/DD/YYYY": "%m/%d/%Y",
    "DD/MM/YYYY": "%d/%m/%Y",
}
Function = Callable[[pd.DataFrame, dict[str, Any]], tuple[pd.DataFrame, str]]
FUNCTION_REGISTRY: dict[str, Function] = {}


def approved(name: str):
    """Register an operation that the executor is permitted to invoke."""
    def decorate(function: Function) -> Function:
        FUNCTION_REGISTRY[name] = function
        return function
    return decorate


def annotate_columns(frame: pd.DataFrame, sample_size: int = 12, review_threshold: float = .8) -> list[dict[str, Any]]:
    """Use the typed offline provider with evenly spaced, bounded sample evidence."""
    from backend.core.llm import AnnotationProvider
    from backend.core.mock_llm import MockLLM
    from backend.core.models import ColumnEvidence

    provider: AnnotationProvider = MockLLM(review_threshold)
    labels = {
        "name": "name/text", "identifier": "identifier candidate", "numeric": "numeric candidate",
        "date": "date candidate", "email": "email candidate", "phone": "phone candidate",
        "url": "url candidate", "ip": "ip address candidate", "address": "address candidate",
        "category": "category candidate", "boolean": "boolean", "text": "text", "unknown": "unknown",
    }
    annotations = []
    for name in frame.columns:
        series = frame[name]
        nonnull = series.dropna()
        positions = np.linspace(0, len(nonnull)-1, min(sample_size, len(nonnull)), dtype=int) if len(nonnull) else []
        evidence = ColumnEvidence(
            column_name=str(name), dtype=str(series.dtype),
            samples=[str(nonnull.iloc[int(position)]) for position in positions],
            nonnull_count=len(nonnull), unique_rate=nonnull.nunique()/len(nonnull) if len(nonnull) else 0,
        )
        annotation = provider.annotate(evidence)
        # A numeric sample cannot conceal conflicting values elsewhere in the column.
        if annotation.detected_type == "numeric" and len(nonnull):
            rate = float(pd.to_numeric(nonnull, errors="coerce").notna().mean())
            if rate < 1:
                annotation = annotation.model_copy(update={
                    "detected_type": "text", "confidence": rate,
                    "needs_review": True,
                    "reason": "Mixed numeric and non-numeric values across the full column.",
                    "evidence": [*annotation.evidence, f"Full-column numeric parse rate: {rate:.1%}."]})

        annotations.append({**annotation.model_dump(), "column": str(name),
                            "type": labels[annotation.detected_type]})
    return annotations


def _is_ip(value: str) -> bool:
    import ipaddress
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _is_identifier_label(label: str) -> bool:
    """Recognize labels where numeric conversion could destroy leading zeroes or identity."""
    return bool(re.search(
        r"(?:^|[_\W])(id|identifier|code|zip|postal|account|ssn|phone|mobile|telephone|tel)(?:$|[_\W])",
        label,
    )) or label in {"id", "code", "zip", "postal"}

def _goal_hints(goal: str, config: dict[str, Any]) -> dict[str, Any]:
    """Map a small supported vocabulary to registry options; unknown text is inert."""
    text = goal.casefold()
    hints = dict(config)
    negative = re.compile(r"\b(?:don't|dont|do not|not|never|keep|preserve|avoid|without)(?:\s+\w+){0,3}\s*$")

    def intent(*terms: str):
        for term in terms:
            for match in re.finditer(re.escape(term), text):
                prefix = text[max(0, match.start() - 42):match.start()]
                if not negative.search(prefix):
                    return True
                return False
        return None

    for terms, key in [
        (("duplicate", "duplicates"), "remove_duplicates"),
        (("trim", "whitespace", "leading spaces", "trailing spaces"), "trim_text"),
        (("date", "datetime"), "normalize_dates"),
        (("cap outliers", "clip outliers", "winsorize"), "winsorize_outliers"),
    ]:
        decision = intent(*terms)
        if decision is not None:
            hints[key] = decision
    if intent("median") is False or intent("missing values", "missing") is False:
        hints["missing_strategy"] = "keep"
    elif intent("median") and intent("missing"):
        hints["missing_strategy"] = "fill_numeric_median"
    if intent("drop missing", "remove missing", "incomplete rows"):
        hints["missing_strategy"] = "drop_rows"
    return hints

def normalize_missing_values(frame: pd.DataFrame, config: dict[str, Any]):
    """Convert empty cells and unambiguous textual null markers to actual missing values."""
    result = frame.copy()
    markers = {"", "null", "none", "n/a", "#n/a"}
    changed = 0
    for column in result.select_dtypes(include=["object", "string"]).columns:
        if column in config.get("exclude_columns", []):
            continue
        before = result[column]
        normalized = before.map(
            lambda value: pd.NA if isinstance(value, str) and value.strip().casefold() in markers else value
        )
        changed += int((before.isna() != normalized.isna()).sum())
        result[column] = normalized
    return result, f"Converted blank and explicit null markers to missing values ({changed} cells)."


@approved("normalize_missing_values")
def normalize_missing_values_operation(frame, config):
    return normalize_missing_values(frame, config)


def column_kind(column):
    tokens = set(re.findall(r"[a-z0-9]+", str(column).casefold()))
    for kind, labels in [
        ("email", {"email"}), ("url", {"url", "website", "link"}),
        ("phone", {"phone", "mobile", "telephone", "tel"}), ("ip", {"ip"}),
        ("datetime", {"datetime", "timestamp"}), ("date", {"date", "dob"}),
        ("name", {"name", "firstname", "lastname"}), ("address", {"address"}),
        ("location", {"location"}),
    ]:
        if tokens & labels:
            return kind
    return "text"


def apply_rules(frame, rules):
    result = frame.copy(deep=True)
    audit = []
    for rule in rules:
        cleaned = clean_type(result, rule["column"], rule["operation"], **rule["parameters"])
        result[rule["column"]] = cleaned.series
        audit.append(cleaned.summary())
    changed = sum(item["statistics"]["changed"] for item in audit)
    unresolved = sum(item["statistics"]["invalid"] for item in audit)
    return result, f"Validated {len(audit)} columns; changed {changed} cells; flagged {unresolved} unresolved values.", audit


@approved("standardize_columns")
def standardize_columns(frame, config):
    return apply_rules(frame, config["rules"])


@approved("trim_text")
def trim_text(frame, config):
    # Typed columns are normalized by their own validators; do not alter an
    # invalid email/date/phone before the validator can preserve its original.
    rules = [{"column": col, "operation": column_kind(col), "parameters": {}}
             for col in frame.select_dtypes(include=["object", "string"]).columns
             if col not in config.get("exclude_columns", [])
             and column_kind(col) in {"text", "name", "address", "location"}]
    return apply_rules(frame, rules)


@approved("normalize_dates")
def normalize_dates(frame, config):
    rules = []
    for col in frame.columns:
        if col in config.get("exclude_columns", []):
            continue
        kind = column_kind(col)
        if kind in {"date", "datetime"} or col in config.get("date_columns", []):
            kind = kind if kind in {"date", "datetime"} else "date"
            parameters = {} if kind == "datetime" else {
                "target_format": config.get("target_date_format", "YYYY-MM-DD"),
                "date_order": config.get("date_order", "reject")}
            rules.append({"column": col, "operation": kind, "parameters": parameters})
    return apply_rules(frame, rules)


@approved("normalize_identifiers")
def normalize_identifiers(frame, config):
    rules = []
    for col in frame.select_dtypes(include=["object", "string"]).columns:
        kind = column_kind(col)
        if col in config.get("exclude_columns", []) or kind not in {"email", "phone", "url", "ip"}:
            continue
        parameters = {"lowercase_local": config.get("email_lowercase_local", False)} if kind == "email" else (
            {"region": config.get("phone_region")} if kind == "phone" else {})
        rules.append({"column": col, "operation": kind, "parameters": parameters})
    return apply_rules(frame, rules)


@approved("normalize_categories")
def normalize_categories(frame: pd.DataFrame, config: dict[str, Any]):
    """Collapse case/whitespace variants to the most frequent observed spelling."""
    from collections import Counter
    result = frame.copy(); changed = 0
    for column in result.select_dtypes(include=["object", "string"]).columns:
        if column in config.get("exclude_columns", []):
            continue
        nonnull = result[column].dropna()
        label = str(column).casefold()
        categorical_label = any(token in label for token in ("category", "segment", "status", "type", "group", "class", "tier"))
        identity_label = any(token in label for token in ("name", "address", "email", "url", "website", "link", "phone", "mobile", "tel", "ip", "date", "time", "id"))
        low_cardinality = len(nonnull) and nonnull.nunique() <= max(2, int(len(nonnull) * .2))
        if not len(nonnull) or not (categorical_label or (low_cardinality and not identity_label)):
            continue
        groups = {}
        for value in nonnull:
            groups.setdefault(str(value).strip().casefold(), []).append(str(value))
        mapping = {}
        for key, values in groups.items():
            counts = Counter(values)
            mapping[key] = max(values, key=lambda value: (counts[value], value.istitle(), -len(value)))
        before = result[column]
        result[column] = before.map(lambda value: mapping.get(str(value).strip().casefold(), value) if pd.notna(value) else value)
        changed += int((before.astype("string") != result[column].astype("string")).fillna(False).sum())
    return result, f"Canonicalized case/whitespace category variants ({changed} values)."


@approved("convert_numeric")
def convert_numeric(frame: pd.DataFrame, config: dict[str, Any]):
    result = frame.copy()
    converted = []
    for column in result.select_dtypes(include=["object", "string"]).columns:
        if column in config.get("exclude_columns", []):
            continue
        label = str(column).casefold()
        if _is_identifier_label(label) or any(token in label for token in ("email", "ip", "name", "address", "url", "website", "link")):
            continue
        source = result[column]
        values = []
        try:
            for value in source:
                if pd.isna(value):
                    values.append(float("nan"))
                    continue
                raw = str(value).strip()
                if re.match(r"^[+-]?0[0-9]", raw):
                    raise ValueError("Leading-zero identifier candidate.")
                parsed = number(raw, ".")
                if len(parsed.as_tuple().digits) > 15:
                    raise ValueError("Numeric precision requires review.")
                values.append(int(parsed) if parsed == parsed.to_integral_value() else float(parsed))
        except ValueError:
            continue
        if source.notna().any():
            result[column] = values
            converted.append(str(column))
    return result, ("Converted high-confidence numeric columns: " + ", ".join(converted) + "." if converted
                    else "No text columns were fully parseable without identity or precision risk.")


@approved("cap_outliers")
def cap_outliers(frame: pd.DataFrame, _: dict[str, Any]):
    result, capped = frame.copy(), []
    for column in result.select_dtypes(include=[np.number]).columns:
        if _is_identifier_label(str(column).casefold()):
            continue
        values = result[column]
        bounds = iqr_bounds(values)
        if bounds is None:
            continue
        mask = flagged_mask(values, bounds).fillna(False)
        count = int(mask.sum())
        if count:
            adjusted = values.astype("float64")
            adjusted.loc[mask] = adjusted.loc[mask].clip(*bounds)
            result[column] = adjusted
            capped.append(f"{column}: {count}")
    return result, "IQR-capped outliers (1.5×IQR): " + (", ".join(capped) if capped else "none detected") + "."


@approved("handle_missing")
def handle_missing(frame: pd.DataFrame, config: dict[str, Any]):
    strategy = config.get("missing_strategy", "keep")
    if strategy == "keep":
        return frame.copy(), "Kept missing values unchanged."
    if strategy == "drop_rows":
        result = frame.dropna().reset_index(drop=True)
        return result, f"Dropped {len(frame) - len(result)} rows containing missing values."
    if strategy == "fill_numeric_median":
        result = frame.copy()
        columns = list(result.select_dtypes(include=[np.number]).columns)
        for column in columns:
            if result[column].isna().any() and result[column].notna().any():
                result[column] = result[column].astype("float64").fillna(result[column].median())
        return result, f"Filled missing values in numeric columns using medians ({len(columns)} columns checked)."
    raise ValueError("Unsupported missing-value strategy.")


@approved("remove_duplicates")
def remove_duplicates(frame: pd.DataFrame, _: dict[str, Any]):
    result = frame.drop_duplicates().reset_index(drop=True)
    return result, f"Removed {len(frame) - len(result)} duplicate rows."


class EmptyArguments(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class ColumnArguments(EmptyArguments):
    exclude_columns: list[str] = Field(default_factory=list)


class DateArguments(ColumnArguments):
    target_date_format: Literal["YYYY-MM-DD", "MM/DD/YYYY", "DD/MM/YYYY"] = "YYYY-MM-DD"
    date_order: Literal["reject", "DMY", "MDY"] = "reject"
    date_columns: list[str] = Field(default_factory=list)


class ContactArguments(ColumnArguments):
    phone_region: Literal["IN", "US", "GB"] | None = None
    email_lowercase_local: bool = False


class MissingArguments(EmptyArguments):
    missing_strategy: Literal["keep", "drop_rows", "fill_numeric_median"] = "keep"


class RuleArguments(EmptyArguments):
    rules: list[ColumnRule] = Field(max_length=200)


ARGUMENT_SCHEMAS = {
    "normalize_missing_values": ColumnArguments, "trim_text": ColumnArguments,
    "normalize_dates": DateArguments, "normalize_identifiers": ContactArguments,
    "normalize_categories": ColumnArguments, "convert_numeric": ColumnArguments,
    "cap_outliers": EmptyArguments, "handle_missing": MissingArguments,
    "remove_duplicates": EmptyArguments, "standardize_columns": RuleArguments,
}


def build_plan(config):
    plan = []
    rules = [ColumnRule.model_validate(rule).model_dump() for rule in config.get("column_rules", [])]
    selected = [rule["column"] for rule in rules]
    if len(set(selected)) != len(selected):
        raise ValueError("Choose at most one explicit standardizer for each column.")
    excluded = {"exclude_columns": selected}
    if config.get("normalize_missing_values", True):
        plan.append(("normalize_missing_values", excluded))
    if config.get("trim_text", True):
        plan.append(("trim_text", excluded))
    if config.get("normalize_dates", True):
        plan.append(("normalize_dates", {**excluded,
            "target_date_format": config.get("target_date_format", "YYYY-MM-DD"),
            "date_order": config.get("date_order", "reject"),
            "date_columns": config.get("date_columns", [])}))
    if config.get("normalize_identifiers", True):
        plan.append(("normalize_identifiers", {**excluded,
            "phone_region": config.get("phone_region"),
            "email_lowercase_local": config.get("email_lowercase_local", False)}))
    if config.get("normalize_categories", True):
        plan.append(("normalize_categories", excluded))
    if config.get("convert_numeric", True):
        plan.append(("convert_numeric", excluded))
    if rules:
        plan.append(("standardize_columns", {"rules": rules}))
    if config.get("winsorize_outliers", False):
        plan.append(("cap_outliers", {}))
    if config.get("missing_strategy", "keep") != "keep":
        plan.append(("handle_missing", {"missing_strategy": config["missing_strategy"]}))
    if config.get("remove_duplicates", True):
        plan.append(("remove_duplicates", {}))
    return plan


def validate_plan(plan, columns):
    validated = []
    for name, parameters in plan:
        if name not in FUNCTION_REGISTRY or name not in ARGUMENT_SCHEMAS:
            raise ValueError("Unapproved operation.")
        parameters = ARGUMENT_SCHEMAS[name].model_validate(parameters).model_dump()
        if name == "normalize_dates":
            validate_arguments("date", {"target_format": parameters["target_date_format"], "date_order": parameters["date_order"]})
        if name == "standardize_columns":
            for rule in parameters["rules"]:
                if rule["column"] not in columns:
                    raise ValueError("Selected column does not exist.")
                validate_arguments(rule["operation"], rule["parameters"])
        validated.append((name, parameters))
    return validated


def _validate_result(frame: pd.DataFrame, original_columns: list[Any], previous_rows: int) -> None:
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("Approved operation must return a DataFrame.")
    if list(frame.columns) != original_columns:
        raise ValueError("Transformation changed the dataset schema unexpectedly.")
    if len(frame) > MAX_ROWS or len(frame.columns) > MAX_COLUMNS:
        raise ValueError("Transformation output exceeds configured dataset limits.")
    if len(frame) > previous_rows:
        raise ValueError("Approved operation unexpectedly increased the number of rows.")


def _data_findings(frame: pd.DataFrame, annotations: list[dict[str, Any]]) -> dict[str, int]:
    text_columns = frame.select_dtypes(include=["object", "string"]).columns
    whitespace_cells = sum(
        int(frame[column].map(lambda value: isinstance(value, str) and value != value.strip()).sum())
        for column in text_columns
    )
    blank_markers = sum(
        int(frame[column].map(lambda value: isinstance(value, str) and value.strip().casefold() in {"", "null", "none", "n/a", "#n/a"}).sum())
        for column in text_columns
    )
    return {
        "rows": int(len(frame)), "columns": int(len(frame.columns)),
        "missing_cells": int(frame.isna().sum().sum()),
        "duplicate_rows": int(frame.duplicated().sum()),
        "whitespace_cells": whitespace_cells,
        "blank_markers": blank_markers,
        "annotated_columns": int(len(annotations)),
    }


def run_workflow(original: pd.DataFrame, config: dict[str, Any], on_trace: Callable[[dict[str, Any]], None] | None = None) -> dict[str, Any]:
    """Run the explicit graph; retain the public API for callers and benchmarks."""
    from backend.agent_graph import run_graph
    return run_graph(original, config, on_trace)
