from dataclasses import dataclass
from typing import Any, Literal
import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    invalid_policy: Literal["preserve", "null", "raise"] = "preserve"

class CellIssue(ValueError):
    """Internal reason code only, never source cell contents."""
    def __init__(self, code):
        self.code = code
        super().__init__(code)

class CleaningRejected(ValueError):
    pass

def is_missing(value):
    return bool(pd.isna(value)) if pd.api.types.is_scalar(value) else False

def same_value(left, right):
    if is_missing(left) or is_missing(right):
        return is_missing(left) and is_missing(right)
    if not pd.api.types.is_scalar(left) or not pd.api.types.is_scalar(right):
        return left is right
    return type(left) is type(right) and bool(left == right)

@dataclass(frozen=True)
class CleanResult:
    original: pd.Series
    series: pd.Series
    valid_mask: pd.Series
    changed_mask: pd.Series
    invalid_mask: pd.Series
    missing_mask: pd.Series
    statistics: dict[str, int]
    warnings: list[dict]
    metadata: dict

    def summary(self):
        return {**self.metadata, "statistics": self.statistics, "warnings": self.warnings,
                "changed_row_positions": np.flatnonzero(self.changed_mask.to_numpy()).tolist()[:30],
                "changed_positions_truncated": self.statistics["changed"] > 30,
                "row_reference": "zero-based input position at this operation; before row removal"}

class ColumnRule(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    column: str = Field(min_length=1, max_length=500)
    operation: str = Field(min_length=1, max_length=40)
    parameters: dict[str, Any] = Field(default_factory=dict)
