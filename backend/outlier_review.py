"""Finite-value IQR policy shared by review, profiling and optional capping."""
import numpy as np
import pandas as pd


def iqr_bounds(values: pd.Series):
    finite = values.astype(float).replace([np.inf, -np.inf], np.nan).dropna()
    if len(finite) < 4:
        return None
    q1, q3 = finite.quantile([.25, .75])
    spread = q3 - q1
    low, high = q1 - 1.5 * spread, q3 + 1.5 * spread
    if spread <= 0 or not (np.isfinite(low) and np.isfinite(high)):
        return None
    return float(low), float(high)


def flagged_mask(values, bounds):
    return np.isfinite(values) & ((values < bounds[0]) | (values > bounds[1]))


def review_column(series, *, protected, source_positions=None, original=False):
    if protected or pd.api.types.is_bool_dtype(series) or pd.api.types.infer_dtype(series.dropna()) == "boolean":
        return {"reason": "Identifier or boolean field", "count": None, "examples": []}
    numbers = pd.to_numeric(series, errors="coerce")
    if (series.notna() & numbers.isna()).any() or pd.api.types.is_datetime64_any_dtype(series):
        return {"reason": "Column contains non-numeric values", "count": None, "examples": []}
    values = numbers.to_numpy(dtype=float, na_value=np.nan)
    bounds = iqr_bounds(pd.Series(values))
    if bounds is None:
        return {"reason": "Requires four finite values and a nonzero, finite IQR range", "count": None, "examples": []}
    positions = np.flatnonzero(flagged_mask(values, bounds))
    examples = []
    for i in positions[:10]:
        source = int(i) if original else source_positions[i] if source_positions is not None else None
        examples.append({"row": int(i)+1, "source_row": None if source is None else source+1, "value": float(values[i])})
    return {"count": len(positions), "lower": bounds[0], "upper": bounds[1], "examples": examples}

