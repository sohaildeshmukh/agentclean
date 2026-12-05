"""Local, durable per-run workspaces. No pickle or caller-controlled file paths."""
from __future__ import annotations

import io
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import pandas as pd

from backend.core.models import RunManifest


class WorkspaceError(RuntimeError):
    """A stored run could not be read or committed safely."""


class RunWorkspace:
    """Preserve source bytes and atomically commit versioned cleaned snapshots."""

    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, run_id: str, artifact: str) -> Path:
        if str(UUID(run_id)) != run_id:
            raise ValueError("Invalid run identifier.")
        allowed = {"manifest.json", "source.csv", "source.xlsx", "original.json"}
        if artifact not in allowed and not re.fullmatch(r"cleaned_[0-9a-f]{32}\.json", artifact):
            raise ValueError("Invalid artifact.")
        path = (self.root / run_id / artifact).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Workspace path escape.")
        return path

    @staticmethod
    def _atomic_write(path: Path, content: bytes) -> None:
        temporary = path.with_name(path.name + "." + uuid4().hex + ".tmp")
        try:
            with temporary.open("xb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)

    @staticmethod
    def _frame_bytes(frame: pd.DataFrame) -> bytes:
        # Table JSON stores a schema and avoids executing serialized Python objects.
        return frame.to_json(orient="table", index=False, date_format="iso",
                             double_precision=15).encode("utf-8")

    def create(self, run_id: str, filename: str, content_type: str, raw: bytes,
               frame: pd.DataFrame, profile: dict) -> RunManifest:
        suffix = filename.rsplit(".", 1)[-1].lower()
        manifest = RunManifest(
            run_id=UUID(run_id), original_filename=filename, content_type=content_type,
            source_extension=suffix, created_at=datetime.now(timezone.utc).isoformat(),
            original_profile=profile,
        )
        manifest_path = self._path(run_id, "manifest.json")
        manifest_path.parent.mkdir(parents=True, exist_ok=False)
        # Immutable source file. A repeated run ID cannot overwrite an existing upload.
        with self._path(run_id, f"source.{suffix}").open("xb") as handle:
            handle.write(raw)
            handle.flush()
            os.fsync(handle.fileno())
        self._atomic_write(self._path(run_id, "original.json"), self._frame_bytes(frame))
        self._atomic_write(manifest_path, manifest.model_dump_json().encode("utf-8"))
        return manifest

    def manifest(self, run_id: str) -> RunManifest | None:
        path = self._path(run_id, "manifest.json")
        if not path.exists():
            return None
        try:
            result = RunManifest.model_validate_json(path.read_text(encoding="utf-8"))
            if str(result.run_id) != run_id:
                raise ValueError("Manifest ID does not match directory.")
            return result
        except (OSError, ValueError) as exc:
            raise WorkspaceError("Stored run metadata is unavailable.") from exc

    def save_result(self, run_id: str, frame: pd.DataFrame, report: dict) -> None:
        manifest = self.manifest(run_id)
        if manifest is None:
            raise WorkspaceError("Stored run not found.")
        artifact = f"cleaned_{uuid4().hex}.json"
        self._atomic_write(self._path(run_id, artifact), self._frame_bytes(frame))
        # The manifest switches to a complete immutable snapshot only after it exists.
        updated = manifest.model_copy(update={
            "status": "cleaned", "cleaned_artifact": artifact, "report": report,
        })
        self._atomic_write(self._path(run_id, "manifest.json"), updated.model_dump_json().encode("utf-8"))

    def load(self, run_id: str) -> dict | None:
        try:
            manifest = self.manifest(run_id)
        except ValueError:
            return None
        if manifest is None:
            return None

        def read_frame(artifact):
            try:
                return pd.read_json(io.StringIO(self._path(run_id, artifact).read_text(encoding="utf-8")),
                                    orient="table")
            except (OSError, ValueError, KeyError, TypeError) as exc:
                raise WorkspaceError("Stored dataset snapshot is unavailable.") from exc

        return {
            "original": read_frame("original.json"),
            "cleaned": read_frame(manifest.cleaned_artifact) if manifest.cleaned_artifact else None,
            "name": manifest.original_filename, "created_at": manifest.created_at,
            "profile": manifest.original_profile, "report": manifest.report, "_persisted": True,
        }

    def list_jobs(self, limit: int = 25) -> list[dict]:
        if not self.root.exists():
            return []
        jobs = []
        for folder in self.root.iterdir():
            if not folder.is_dir():
                continue
            try:
                manifest = self.manifest(folder.name)
            except (ValueError, WorkspaceError):
                continue
            if manifest is None:
                continue
            profile = (manifest.report or {}).get("result_profile") or manifest.original_profile
            jobs.append({
                "id": str(manifest.run_id), "created_at": manifest.created_at,
                "status": manifest.status, "original_filename": manifest.original_filename,
                "row_count": profile.get("rows", 0), "column_count": profile.get("columns", 0),
            })
        return sorted(jobs, key=lambda job: job["created_at"], reverse=True)[:limit]
