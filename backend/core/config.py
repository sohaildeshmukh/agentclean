"""Explicit configuration anchored to the project, independent of the terminal directory."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Literal, Mapping

from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseModel):
    """Public runtime settings; credentials intentionally stay out of this model."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    runs_dir: Path = PROJECT_ROOT / "runs"
    provider: Literal["mock"] = "mock"
    annotation_sample_size: int = Field(default=12, ge=1, le=100)
    review_threshold: float = Field(default=0.8, ge=0, le=1)
    max_upload_bytes: int = Field(default=15 * 1024 * 1024, gt=0, le=100 * 1024 * 1024)
    max_rows: int = Field(default=100_000, gt=0, le=100_000)
    max_columns: int = Field(default=200, gt=0, le=200)

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> "Settings":
        """Read a specified mapping for tests, or the project .env plus OS overrides."""
        if env is None:
            source = {}
            if os.environ.get("AGENTCLEAN_LOAD_ENV", "1") != "0":
                source.update({k: v for k, v in dotenv_values(PROJECT_ROOT / ".env").items() if v is not None})
            source.update(os.environ)
        else:
            source = dict(env)
        names = {
            "AGENTCLEAN_RUNS_DIR": "runs_dir", "AGENTCLEAN_PROVIDER": "provider",
            "AGENTCLEAN_ANNOTATION_SAMPLES": "annotation_sample_size",
            "AGENTCLEAN_REVIEW_THRESHOLD": "review_threshold",
        }
        values = {field: source[key] for key, field in names.items() if source.get(key)}
        if "runs_dir" in values:
            path = Path(values["runs_dir"])
            values["runs_dir"] = (path if path.is_absolute() else PROJECT_ROOT / path).resolve()
        return cls(**values)
