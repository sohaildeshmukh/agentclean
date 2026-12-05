from types import MappingProxyType
import time
import pandas as pd
from .base import CellIssue, CleaningRejected, CleanResult, is_missing, same_value
from . import standardizers as s

REGISTRY = MappingProxyType({
    "text": (s.TextOptions, s.text), "name": (s.TextOptions, s.text),
    "address": (s.TextOptions, s.text), "location": (s.TextOptions, s.text),
    "date": (s.DateOptions, s.date_value), "datetime": (s.DatetimeOptions, s.datetime_value),
    "email": (s.EmailOptions, s.email), "phone": (s.PhoneOptions, s.phone),
    "url": (s.UrlOptions, s.url), "ip": (s.IpOptions, s.ip),
    "currency": (s.CurrencyOptions, s.currency), "percentage": (s.PercentageOptions, s.percentage),
    "duration": (s.DurationOptions, s.duration), "temperature": (s.TemperatureOptions, s.temperature),
})

def validate_arguments(operation, parameters):
    if operation not in REGISTRY:
        raise ValueError("Unknown standardization operation.")
    model, _ = REGISTRY[operation]
    options = model.model_validate(parameters)
    if operation == "date":
        expected = {"MM/DD/YYYY": "MDY", "DD/MM/YYYY": "DMY"}.get(options.target_format)
        if expected and options.date_order not in {"reject", expected}:
            raise ValueError("Date input order conflicts with output order; use ISO output.")
    return options

def describe_registry():
    return [{"operation": name, "arguments": model.model_json_schema()} for name, (model, _) in REGISTRY.items()]

def clean_type(frame, column_name, operation, target_format=None, **options):
    parameters = dict(options)
    if target_format is not None:
        parameters["target_format"] = target_format
    validated = validate_arguments(operation, parameters)
    if not isinstance(frame, pd.DataFrame) or not frame.columns.is_unique:
        raise ValueError("A DataFrame with unique column labels is required.")
    if column_name not in frame.columns:
        raise ValueError("Selected column does not exist.")
    if len(frame) > 100_000 or len(frame.columns) > 200:
        raise ValueError("Dataset exceeds supported limits.")
    source = frame[column_name].copy(deep=True)
    transform = REGISTRY[operation][1]
    output, valid, invalid, missing, changed, issues = [], [], [], [], [], {}
    started = time.monotonic()
    for position, value in enumerate(source):
        if position % 256 == 0 and time.monotonic() - started > 15:
            raise CleaningRejected("COLUMN_TIME_LIMIT: no partial column committed.")
        absent = is_missing(value)
        is_valid, is_invalid, fixed = False, False, value
        if not absent:
            try:
                fixed = transform(value, validated)
                is_valid = True
            except CellIssue as exc:
                is_invalid = True
                group = issues.setdefault(exc.code, {"code": exc.code, "count": 0, "row_positions": []})
                group["count"] += 1
                if len(group["row_positions"]) < 20:
                    group["row_positions"].append(position)
                if validated.invalid_policy == "raise":
                    raise CleaningRejected("INVALID_VALUE: selected column was not changed.") from None
                if validated.invalid_policy == "null":
                    fixed = pd.NA
        output.append(fixed)
        valid.append(is_valid)
        invalid.append(is_invalid)
        missing.append(absent)
        changed.append(not same_value(value, fixed))
    def mask(values):
        return pd.Series(values, index=source.index, dtype=bool, name=column_name)
    series = pd.Series(output, index=source.index, dtype=object, name=column_name)
    statistics = {"total": len(source), "valid": sum(valid), "invalid": sum(invalid), "missing": sum(missing), "changed": sum(changed)}
    return CleanResult(source, series, mask(valid), mask(changed), mask(invalid), mask(missing),
        statistics, list(issues.values()), {"operation": operation, "column": str(column_name),
        "parameters": validated.model_dump(), "algorithm": "split-validate-transform", "version": 1})
