import pandas as pd
import pytest
from fastapi import HTTPException

from backend.main import DATASETS, CleanOptions, clean, export, profile
from backend.workflow import FUNCTION_REGISTRY, MAX_ATTEMPTS, run_workflow


@pytest.fixture(autouse=True)
def disable_external_store(monkeypatch):
    # Unit/integration tests are intentionally offline and never write to a configured Supabase project.
    import backend.main as api
    monkeypatch.setattr(api, "STORE", None)


def test_profile_and_standardization_pipeline():
    frame = pd.DataFrame({"name": ["  Ada  ", "Ada", "Bob"], "date": ["2025/01/02"] * 2 + ["2025/02/03"], "value": [2, 2, None]})
    result = profile(frame)
    assert result["rows"] == 3
    assert result["column_profile"][0]["dtype"] == "text"
    DATASETS.clear()
    DATASETS["test-id"] = {"original": frame, "cleaned": None, "name": "people.csv"}
    cleaned = clean(CleanOptions(dataset_id="test-id"))
    assert cleaned["profile"]["rows"] == 2
    assert cleaned["cleaning_summary"]["rows_before"] == 3
    assert cleaned["cleaning_summary"]["rows_after"] == 2
    assert cleaned["cleaning_summary"]["duplicate_rows_removed"] == 1
    assert cleaned["preview"][0]["name"] == "Ada"
    roles = [step["agent"] for step in cleaned["trace"]]
    assert roles[:3] == ["Data Profiler", "Column-type Annotator", "Cleaning Planner"]
    assert roles[-1] == "Quality Validator"
    assert "Code Executor" in roles
    assert cleaned["annotations"][0]["type"] == "name/text"
    result = export("test-id", "csv")
    assert result.status_code == 200
    assert result.media_type == "text/csv"
    assert "people_cleaned.csv" in result.headers["content-disposition"]


def test_invalid_options_sessions_and_export_format():
    DATASETS["test-id"] = {"original": pd.DataFrame({"value": [1]}), "cleaned": None, "name": "data.csv"}
    with pytest.raises(HTTPException) as invalid:
        clean(CleanOptions(dataset_id="test-id", missing_strategy="execute_code"))
    assert invalid.value.status_code == 400
    with pytest.raises(HTTPException) as expired:
        clean(CleanOptions(dataset_id="missing"))
    assert expired.value.status_code == 404
    clean(CleanOptions(dataset_id="test-id"))
    with pytest.raises(HTTPException) as bad_format:
        export("test-id", "json")
    assert bad_format.value.status_code == 400


def test_numeric_conversion_outlier_cap_and_missing_fill():
    frame = pd.DataFrame({"score": ["1", "2", "3", "100", None]})
    DATASETS["numeric-test"] = {"original": frame, "cleaned": None, "name": "scores.csv"}
    result = clean(CleanOptions(dataset_id="numeric-test", remove_duplicates=False,
                                winsorize_outliers=True, missing_strategy="fill_numeric_median"))
    assert result["profile"]["rows"] == 5
    assert result["preview"][0]["score"] == 1
    assert result["preview"][3]["score"] < 100
    assert any("IQR-capped" in action for action in result["actions"])


def test_goal_vocabulary_selects_only_registered_operations():
    frame = pd.DataFrame({"name": ["  Ada  ", "Bob"]})
    DATASETS["goal-test"] = {"original": frame, "cleaned": None, "name": "names.csv"}
    result = clean(CleanOptions(dataset_id="goal-test", goal="trim whitespace", trim_text=False,
                                normalize_dates=False, convert_numeric=False, remove_duplicates=False))
    assert result["preview"][0]["name"] == "Ada"
    assert {"trim_text", "normalize_dates", "normalize_identifiers", "normalize_categories", "convert_numeric", "cap_outliers", "handle_missing", "remove_duplicates"} <= set(FUNCTION_REGISTRY)


def test_executor_uses_bounded_retry(monkeypatch):
    calls = []
    def always_fails(frame, config):
        calls.append(1)
        raise ValueError("expected test failure")
    monkeypatch.setitem(FUNCTION_REGISTRY, "trim_text", always_fails)
    with pytest.raises(RuntimeError):
        run_workflow(pd.DataFrame({"name": ["Ada"]}), {
            "trim_text": True, "normalize_dates": False, "convert_numeric": False,
            "winsorize_outliers": False, "missing_strategy": "keep", "remove_duplicates": False,
        })
    assert len(calls) == MAX_ATTEMPTS == 2


def test_target_date_format_is_validated():
    DATASETS["date-test"] = {"original": pd.DataFrame({"order_date": ["Jan 2, 2025"]}), "cleaned": None, "name": "dates.csv"}
    with pytest.raises(HTTPException) as invalid:
        clean(CleanOptions(dataset_id="date-test", target_date_format="arbitrary-format"))
    assert invalid.value.status_code == 400
    result = clean(CleanOptions(dataset_id="date-test", target_date_format="MM/DD/YYYY",
                                trim_text=False, convert_numeric=False, remove_duplicates=False))
    assert result["preview"][0]["order_date"] == "01/02/2025"

def test_negative_goal_does_not_apply_transformations():
    frame = pd.DataFrame({"name": ["  Ada  ", "Ada"]})
    DATASETS["negative-goal"] = {"original": frame, "cleaned": None, "name": "names.csv"}
    result = clean(CleanOptions(dataset_id="negative-goal", goal="do not remove duplicates and keep whitespace"))
    assert result["profile"]["rows"] == 2
    assert result["preview"][0]["name"] == "  Ada  "

def test_contact_category_normalization_preserves_invalid_values():
    from backend.workflow import run_workflow
    frame = pd.DataFrame({
        "email": [" ADA@EXAMPLE.COM ", "invalid-email"],
        "phone": ["+1 (415) 555-0100", "123"],
        "ip_address": ["2001:0db8::1", "not-an-ip"],
        "category": [" gold ", "Gold"],
    })
    result = run_workflow(frame, {"trim_text": False, "normalize_dates": False,
        "normalize_identifiers": True, "normalize_categories": True, "convert_numeric": False,
        "winsorize_outliers": False, "missing_strategy": "keep", "remove_duplicates": False})["dataframe"]
    assert result.loc[0, "email"] == "ADA@example.com"
    assert result.loc[1, "email"] == "invalid-email"
    assert result.loc[0, "phone"] == "+14155550100"
    assert result.loc[1, "phone"] == "123"
    assert result.loc[0, "ip_address"] == "2001:db8::1"
    assert result.loc[1, "ip_address"] == "not-an-ip"
    assert result["category"].nunique() == 1


def test_upload_rejects_unsupported_and_malformed_input():
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    unsupported = client.post("/api/upload", files={"file": ("data.txt", b"hello", "text/plain")})
    malformed = client.post("/api/upload", files={"file": ("bad.csv", b'"unterminated', "text/csv")})
    assert unsupported.status_code == 400
    assert malformed.status_code == 400


def test_streaming_clean_endpoint_emits_trace_and_result():
    from fastapi.testclient import TestClient
    from backend.main import app
    client = TestClient(app)
    uploaded = client.post("/api/upload", files={"file": ("sample.csv", b"name,date\n Ada ,2025-01-02\n", "text/csv")})
    assert uploaded.status_code == 200
    response = client.post("/api/clean/stream", json={"dataset_id": uploaded.json()["dataset_id"]})
    assert response.status_code == 200
    body = response.text
    assert '"type": "trace"' in body
    assert '"type": "result"' in body
    assert '"type":"done"' in body


def test_stream_sends_cleaned_result_before_slow_supabase_save(monkeypatch):
    import time
    import backend.main as api
    from fastapi.testclient import TestClient

    class SlowStore:
        def save_result(self, *args, **kwargs):
            time.sleep(0.2)
            raise RuntimeError("simulated slow save failure")

    monkeypatch.setattr(api, "STORE", SlowStore())
    frame = pd.DataFrame({"name": ["  Ada  ", "Bob"]})
    api.DATASETS["slow-save-stream"] = {"original": frame, "cleaned": None,
        "name": "people.csv", "profile": api.profile(frame), "created_at": "2026-10-10T10:00:00+00:00"}
    response = TestClient(api.app).post("/api/clean/stream", json={"dataset_id": "slow-save-stream"})
    body = response.text
    assert response.status_code == 200
    assert body.index('"type": "result"') < body.index('"type": "warning"')
    assert '"type":"done"' in body


def test_ml_ready_export_encodes_and_scales():
    from backend.main import prepare_ml_frame
    frame = pd.DataFrame({"amount": [1.0, None, 3.0, 4.0], "segment": ["A", "A", "B", "B"]})
    ready = prepare_ml_frame(frame)
    assert len(ready) == len(frame)
    assert "numeric__amount" in ready.columns
    assert any(column.startswith("categorical__segment_") for column in ready.columns)
    assert ready.isna().sum().sum() == 0


def test_local_chat_and_session_health_do_not_require_external_services(monkeypatch):
    from fastapi.testclient import TestClient
    import backend.main as api
    monkeypatch.setattr(api, "STORE", None)
    client = TestClient(api.app)
    health = client.get("/api/health").json()
    assert health["persistence"] == "local"
    assert health["database_connected"] is False
    answer = client.post("/api/chat", json={"message": "Explain this project"}).json()
    assert "data-preparation project" in answer["reply"]
    assert answer["mode"] == "local-guided"
    assert answer["external_ai_used"] is False


def test_supabase_health_reports_success_only_after_both_checks(monkeypatch):
    import backend.main as api
    class HealthyStore:
        def check_connection(self):
            return True
    monkeypatch.setattr(api, "STORE", HealthyStore())
    result = api.health()
    assert result["persistence"] == "supabase"
    assert result["database_connected"] is True
    assert result["storage_connected"] is True


def test_cleaning_run_report_contains_actions_and_sanitized_before_after_metrics():
    import backend.main as api
    frame = pd.DataFrame({"email": [" X@EXAMPLE.COM ", "x@example.com"], "amount": [1, None]})
    api.DATASETS["report-test"] = {"original": frame, "cleaned": None, "name": "report.csv",
        "profile": api.profile(frame), "created_at": "2026-10-10T10:00:00+00:00"}
    result = api.clean(api.CleanOptions(dataset_id="report-test", remove_duplicates=False))
    report = result["report"]
    assert report["original_filename"] == "report.csv"
    assert report["original_profile"]["rows"] == 2
    assert report["result_profile"]["rows"] == 2
    assert report["actions"]
    assert report["trace"]
    assert report["completed_at"]
    assert all("samples" not in column for column in report["original_profile"]["column_profile"])
    assert api.get_job_report("report-test")["report"]["status"] == "cleaned"


def test_supabase_save_failure_keeps_cleaned_result_downloadable(monkeypatch):
    import backend.main as api
    frame = pd.DataFrame({"name": ["  Ada  ", "Bob"]})
    api.DATASETS["save-failure-test"] = {"original": frame, "cleaned": None,
        "name": "people.csv", "profile": api.profile(frame), "created_at": "2026-10-10T10:00:00+00:00"}

    class BrokenStore:
        def save_result(self, *args, **kwargs):
            raise RuntimeError("simulated Supabase outage")

    monkeypatch.setattr(api, "STORE", BrokenStore())
    result = api.clean(api.CleanOptions(dataset_id="save-failure-test"))
    assert result["persistence_warning"]
    assert api.DATASETS["save-failure-test"]["cleaned"] is not None
    from fastapi.testclient import TestClient
    download = TestClient(api.app).get("/api/export/save-failure-test?format=csv")
    assert download.status_code == 200
    assert b"Ada" in download.content


def test_supabase_store_falls_back_for_legacy_report_schema():
    from backend.supabase_store import SupabaseStore

    class Query:
        def __init__(self, owner):
            self.owner = owner
        def update(self, row):
            self.owner.updates.append(row)
            return self
        def eq(self, *_):
            return self
        def execute(self):
            if len(self.owner.updates) == 1:
                raise RuntimeError("missing options column")

    class TableClient:
        def __init__(self):
            self.updates = []
        def table(self, _):
            return Query(self)

    class Storage:
        def from_(self, _):
            return self
        def upload(self, *_):
            pass

    class Client(TableClient):
        def __init__(self):
            super().__init__()
            self.storage = Storage()

    client = Client()
    store = SupabaseStore(client)
    store.save_result("id", "data.csv", b"x\n1\n", {}, [], [], 1.0, [], {"trim_text": True}, "now")
    assert "options" in client.updates[0]
    assert "options" not in client.updates[1]
    assert client.updates[1]["trace"][-1]["agent"] == "__report_metadata__"


def test_agent_pipeline_profiles_plans_validates_and_preserves_identifiers():
    from backend.workflow import run_workflow

    frame = pd.DataFrame({
        "customer_id": ["0012", "0013", "0013"],
        "revenue": ["$1,200.50", "$2,400.00", "$2,400.00"],
        "notes": ["  N/A ", " ready ", " ready "],
    })
    result = run_workflow(frame, {
        "normalize_missing_values": True, "trim_text": True, "normalize_dates": True,
        "normalize_identifiers": True, "normalize_categories": True,
        "convert_numeric": True, "winsorize_outliers": False,
        "missing_strategy": "keep", "remove_duplicates": True,
    })
    cleaned = result["dataframe"]
    assert cleaned["customer_id"].tolist() == ["0012", "0013"]
    assert cleaned["revenue"].tolist() == ["$1,200.50", "$2,400.00"]  # Currency requires explicit context.
    assert pd.isna(cleaned.loc[0, "notes"])
    assert len(cleaned) == 2
    agents = [event["agent"] for event in result["trace"]]
    assert agents[:3] == ["Data Profiler", "Column-type Annotator", "Cleaning Planner"]
    assert agents[-1] == "Quality Validator"
    assert result["before_findings"]["duplicate_rows"] == 1
    assert result["after_findings"]["duplicate_rows"] == 0
