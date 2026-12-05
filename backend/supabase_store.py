"""Supabase persistence for job metadata and private dataset exports."""
from __future__ import annotations

import os
from typing import Any

from dotenv import load_dotenv
from backend.core.config import PROJECT_ROOT

if os.environ.get("AGENTCLEAN_LOAD_ENV", "1") != "0":
    load_dotenv(PROJECT_ROOT / ".env")


class SupabaseStore:
    def __init__(self, client: Any, bucket: str = "dataagent-files"):
        self.client = client
        self.bucket = bucket

    @classmethod
    def from_env(cls):
        url = os.getenv("SUPABASE_URL", "").strip()
        key = (os.getenv("SUPABASE_SECRET_KEY", "").strip() or
               os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip())
        if not url and not key:
            return None
        if not url or not key:
            raise RuntimeError("Set SUPABASE_URL and either SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY, or leave both empty for session-only mode.")
        try:
            from supabase import create_client
        except ImportError as exc:
            raise RuntimeError("Supabase is configured but its Python client is missing. Install requirements.txt.") from exc
        return cls(create_client(url, key), os.getenv("SUPABASE_STORAGE_BUCKET", "dataagent-files"))

    def check_connection(self):
        """Verify both the database table and configured Storage bucket are reachable."""
        self.client.table("dataset_jobs").select("id").limit(1).execute()
        self.client.storage.from_(self.bucket).list()
        return True

    def _upload(self, path: str, content: bytes, content_type: str):
        self.client.storage.from_(self.bucket).upload(
            path, content, {"content-type": content_type, "upsert": "true"}
        )

    def save_original(self, dataset_id: str, filename: str, content_type: str,
                      raw: bytes, profile: dict[str, Any]):
        suffix = ".xlsx" if filename.lower().endswith(".xlsx") else ".csv"
        path = f"{dataset_id}/original{suffix}"
        self._upload(path, raw, content_type)
        row = {
            "id": dataset_id, "status": "uploaded", "original_filename": filename,
            "content_type": content_type, "row_count": profile["rows"],
            "column_count": profile["columns"], "original_profile": profile,
            "original_storage_path": path,
        }
        try:
            self.client.table("dataset_jobs").insert(row).execute()
        except Exception:
            try:
                self.client.storage.from_(self.bucket).remove([path])
            except Exception:
                pass
            raise
        return path

    def save_result(self, dataset_id: str, filename: str, content: bytes,
                    profile: dict[str, Any], trace: list[dict[str, Any]],
                    actions: list[str], duration_ms: float, annotations: list[dict[str, Any]],
                    options: dict[str, Any], completed_at: str):
        path = f"{dataset_id}/cleaned.csv"
        self._upload(path, content, "text/csv; charset=utf-8")
        common = {
            "status": "cleaned", "result_profile": profile, "trace": trace,
            "actions": actions, "duration_ms": duration_ms,
            "annotations": annotations,
            "cleaned_storage_path": path,
        }
        try:
            self.client.table("dataset_jobs").update({
                **common, "options": options, "completed_at": completed_at,
            }).eq("id", dataset_id).execute()
        except Exception as full_schema_error:
            # Keep older installations usable while they apply the report migration.
            # Store the two newer fields inside trace JSON, which existed in the MVP schema.
            legacy_trace = [*trace, {
                "agent": "__report_metadata__", "options": options,
                "completed_at": completed_at,
            }]
            try:
                self.client.table("dataset_jobs").update({
                    **common, "trace": legacy_trace,
                }).eq("id", dataset_id).execute()
            except Exception:
                raise full_schema_error
        return path

    def list_jobs(self, limit: int = 25) -> list[dict[str, Any]]:
        result = self.client.table("dataset_jobs").select(
            "id,created_at,status,original_filename,row_count,column_count,duration_ms"
        ).order("created_at", desc=True).limit(limit).execute()
        return result.data or []

    def get_job(self, dataset_id: str) -> dict[str, Any] | None:
        result = self.client.table("dataset_jobs").select("*").eq("id", dataset_id).limit(1).execute()
        return result.data[0] if result.data else None

    def download(self, path: str) -> bytes:
        return self.client.storage.from_(self.bucket).download(path)
