"""Validated contracts used by the foundation and later graph nodes."""
from __future__ import annotations

from typing import Any, Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

SemanticType = Literal["unknown", "text", "name", "identifier", "numeric", "date",
                       "email", "phone", "url", "ip", "address", "category", "boolean"]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ColumnEvidence(StrictModel):
    column_name: str = Field(min_length=1)
    dtype: str
    samples: list[Any] = Field(max_length=100)
    nonnull_count: int = Field(ge=0)
    unique_rate: float = Field(ge=0, le=1)


class Annotation(StrictModel):
    column_name: str
    detected_type: SemanticType
    confidence: float = Field(ge=0, le=1)
    reason: str
    evidence: list[str]
    suggested_target_format: str | None = None
    source: Literal["mock"] = "mock"
    needs_review: bool


class Usage(StrictModel):
    provider: Literal["mock"] = "mock"
    model: str = "deterministic-rules-v1"
    llm_calls: int = Field(default=0, ge=0)
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    api_cost_usd: float = Field(default=0, ge=0)


class RunManifest(StrictModel):
    schema_version: Literal[1] = 1
    run_id: UUID
    original_filename: str
    content_type: str
    source_extension: Literal["csv", "xlsx"]
    created_at: str
    status: Literal["uploaded", "cleaned"] = "uploaded"
    original_profile: dict[str, Any]
    cleaned_artifact: str | None = None
    report: dict[str, Any] | None = None
