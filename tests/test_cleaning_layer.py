"""Stage 2 contract, safety, idempotence and API integration regressions."""
import json
from datetime import datetime
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from backend.cleaning_layer.registry import REGISTRY, clean_type, validate_arguments
from backend.cleaning_layer.base import CleaningRejected
from backend.workflow import run_workflow, validate_plan
import backend.main as api

CASES = [
    ("text", "  Hello  world ", "Hello  world", 42, {}),
    ("name", "  Ada  Lovelace ", "Ada  Lovelace", 42, {}),
    ("address", "  12 Main  Road ", "12 Main  Road", 42, {}),
    ("location", "  New Delhi ", "New Delhi", 42, {}),
    ("date", "2024/02/29", "2024-02-29", "2023-02-29", {}),
    ("datetime", "2025-01-02 10:30Z", "2025-01-02T10:30:00+00:00", "2:30pDec 27", {}),
    ("email", " ADA@EXAMPLE.COM ", "ADA@example.com", "a..b@example.com", {}),
    ("phone", "+1 (415) 555-0100", "+14155550100", "123", {}),
    ("url", " HTTPS://Example.COM/a/?b=1#C ", "https://example.com/a/?b=1#C", "javascript:alert(1)", {}),
    ("ip", " 2001:0DB8::0001 ", "2001:db8::1", "999.1.1.1", {}),
    ("currency", "€1.234,50", "EUR 1234.50", "€1.234,567", {"decimal_separator": ","}),
    ("percentage", " 12,50 % ", "12,5%", "0.125", {"decimal_separator": ","}),
    ("duration", " 2h 30m ", "PT9000S", "2:30", {}),
    ("temperature", "32 °f", "0 C", "-274 C", {}),
]

@pytest.mark.parametrize("operation,raw,expected,invalid,parameters", CASES)
def test_registered_contract_and_idempotence(operation, raw, expected, invalid, parameters):
    source = pd.DataFrame({"value": [raw, invalid, None, pd.NA]}, index=[9, 9, 2, 0])
    snapshot = source.copy(deep=True)
    result = clean_type(source, "value", operation, **parameters)
    assert result.series.iloc[0] == expected
    assert result.series.iloc[1] == invalid
    assert result.statistics == {"total": 4, "valid": 1, "invalid": 1, "missing": 2, "changed": 1}
    assert result.valid_mask.tolist() == [True, False, False, False]
    assert result.invalid_mask.tolist() == [False, True, False, False]
    assert result.missing_mask.tolist() == [False, False, True, True]
    assert result.series.index.equals(source.index)
    pd.testing.assert_frame_equal(source, snapshot)
    again = clean_type(result.series.to_frame(), "value", operation, **parameters)
    pd.testing.assert_series_equal(result.series, again.series)
    assert again.statistics["changed"] == 0
    assert raw not in json.dumps(result.warnings)
    assert result.warnings[0]["row_positions"] == [1]

@pytest.mark.parametrize("operation", list(REGISTRY))
def test_empty_and_all_missing_columns(operation):
    for values in ([], [None, pd.NA, float("nan")]):
        result = clean_type(pd.DataFrame({"x": values}), "x", operation)
        assert result.statistics["invalid"] == result.statistics["changed"] == 0
        assert result.statistics["missing"] == len(values)

@pytest.mark.parametrize("operation,raw,expected,bad,parameters", CASES)
def test_every_operation_rejects_unknown_arguments(operation, raw, expected, bad, parameters):
    with pytest.raises(ValidationError):
        clean_type(pd.DataFrame({"x": [raw]}), "x", operation, execute_code="evil")
    with pytest.raises(ValidationError):
        validate_arguments(operation, {"invalid_policy": "drop_rows"})

def test_registry_is_read_only_and_rejects_paths_and_code():
    with pytest.raises(TypeError):
        REGISTRY["eval"] = (None, None)
    for operation in ("../.env", "eval", "__import__('os')"):
        with pytest.raises(ValueError):
            clean_type(pd.DataFrame({"x": ["v"]}), "x", operation)
    with pytest.raises(ValueError):
        clean_type(pd.DataFrame({"x": ["v"]}), "missing", "text")
    with pytest.raises(ValidationError):
        validate_arguments("email", {"lowercase_local": "true"})

@pytest.mark.parametrize("raw", ["03/05/2025", "2:30pDec 27", "tomorrow", "31/02/2025", "01/02/25", "2025-01-01 14:30"])
def test_uncertain_dates_are_preserved(raw):
    result = clean_type(pd.DataFrame({"x": [raw]}), "x", "date")
    assert result.series.iloc[0] == raw
    assert result.invalid_mask.iloc[0]

def test_explicit_date_policy_leap_year_and_non_iso_repeat():
    frame = pd.DataFrame({"x": ["03/05/2025", "29/02/2024", "29/02/2023"]})
    result = clean_type(frame, "x", "date", date_order="DMY")
    assert result.series.tolist() == ["2025-05-03", "2024-02-29", "29/02/2023"]
    result = clean_type(frame, "x", "date", date_order="DMY", target_format="DD/MM/YYYY")
    repeated = clean_type(result.series.to_frame(), "x", "date", date_order="DMY", target_format="DD/MM/YYYY")
    assert repeated.statistics["changed"] == 0
    with pytest.raises(ValueError):
        validate_arguments("date", {"date_order": "DMY", "target_format": "MM/DD/YYYY"})

def test_datetime_keeps_timezone_and_date_does_not_discard_time():
    raw = "2025-01-02T12:30:45+05:30"
    assert clean_type(pd.DataFrame({"x": [raw]}), "x", "datetime").series.iloc[0] == raw
    value = datetime(2025, 1, 2, 12, 30)
    result = clean_type(pd.DataFrame({"x": [value]}), "x", "date")
    assert result.invalid_mask.iloc[0]

def test_phone_region_landline_and_extension_handling():
    raw = "(022) 2345-6789"
    frame = pd.DataFrame({"x": [raw, "12345ext6789"]})
    assert clean_type(frame, "x", "phone").series.iloc[0] == raw
    result = clean_type(frame, "x", "phone", region="IN")
    assert result.series.iloc[0] == "+912223456789"
    assert result.invalid_mask.iloc[1]

@pytest.mark.parametrize("raw", ["https://user:password@example.com/", "https://example.com:99999/", "https://exa mple.com/", "file:///C:/x"])
def test_url_preserves_rejected_source(raw):
    result = clean_type(pd.DataFrame({"x": [raw]}), "x", "url")
    assert result.invalid_mask.iloc[0]
    assert result.series.iloc[0] == raw

def test_url_preserves_path_slash_query_fragment_ipv6_and_explicit_scheme():
    raw = "HTTP://[2001:db8::1]:8080/A/?x=Y#Z"
    result = clean_type(pd.DataFrame({"x": [raw]}), "x", "url")
    assert result.series.iloc[0] == "http://[2001:db8::1]:8080/A/?x=Y#Z"
    result = clean_type(pd.DataFrame({"x": ["example.com/path/"]}), "x", "url", default_scheme="https")
    assert result.series.iloc[0] == "https://example.com/path/"

def test_email_local_case_changes_only_on_explicit_request():
    source = pd.DataFrame({"x": ["Ada@EXAMPLE.COM"]})
    assert clean_type(source, "x", "email").series.iloc[0] == "Ada@example.com"
    assert clean_type(source, "x", "email", lowercase_local=True).series.iloc[0] == "ada@example.com"

def test_currency_explicit_context_and_precision():
    source = pd.DataFrame({"x": ["$1,234.50", "USD 1.234", "EUR 10.00", "$12,34.00"]})
    assert clean_type(source, "x", "currency").invalid_mask.iloc[0]
    result = clean_type(source, "x", "currency", currency="USD")
    assert result.series.iloc[0] == "USD 1234.50"
    assert result.invalid_mask.tolist() == [False, True, True, True]

def test_null_and_raise_policies_are_explicit_and_do_not_mutate_source():
    source = pd.DataFrame({"x": ["bad date", "2025-01-01"]})
    result = clean_type(source, "x", "date", invalid_policy="null")
    assert pd.isna(result.series.iloc[0])
    assert result.changed_mask.iloc[0]
    assert source.iloc[0, 0] == "bad date"
    with pytest.raises(CleaningRejected):
        clean_type(source, "x", "date", invalid_policy="raise")
    assert source.iloc[0, 0] == "bad date"

def test_audit_examples_are_bounded_but_counts_are_complete():
    result = clean_type(pd.DataFrame({"x": ["private-invalid"] * 100}), "x", "ip")
    assert result.statistics["invalid"] == 100
    assert len(result.warnings[0]["row_positions"]) == 20
    assert "private-invalid" not in json.dumps(result.summary())

def test_long_value_and_cell_instructions_stay_inert():
    source = pd.DataFrame({"x": ["__import__('os').system('bad')", "x" * 10001]})
    result = clean_type(source, "x", "email")
    pd.testing.assert_series_equal(source.x, result.series)
    assert result.statistics["invalid"] == 2

def test_explicit_rules_override_automatic_transformations_and_are_audited():
    source = pd.DataFrame({"date": ["03/05/2025", "bad"], "temperature": ["32 F", "100 C"]})
    result = run_workflow(source, {"column_rules": [
        {"column": "date", "operation": "date", "parameters": {"date_order": "DMY"}},
        {"column": "temperature", "operation": "temperature", "parameters": {}}],
        "remove_duplicates": False})
    assert result["dataframe"]["date"].tolist() == ["2025-05-03", "bad"]
    assert result["dataframe"]["temperature"].tolist() == ["0 C", "100 C"]
    audits = result["column_audit"]
    assert len([item for item in audits if item["column"] == "date"]) == 1
    assert sum(item["statistics"]["invalid"] for item in audits) == 1

def test_plan_validation_precedes_all_execution(monkeypatch):
    import backend.workflow as workflow
    calls = []
    monkeypatch.setitem(workflow.FUNCTION_REGISTRY, "trim_text", lambda *a: calls.append(1))
    with pytest.raises(ValueError):
        workflow.run_workflow(pd.DataFrame({"x": [" a "]}), {"column_rules": [
            {"column": "missing", "operation": "text", "parameters": {}}]})
    assert calls == []
    with pytest.raises(ValidationError):
        validate_plan([("trim_text", {"arbitrary": "code"})], ["x"])

def test_numeric_conversion_preserves_leading_zeroes_locale_and_units():
    frame = pd.DataFrame({"code_like": ["0012", "0013"], "revenue": ["$1.00", "$2.00"],
                          "decimal_comma": ["12,50", "13,50"], "amount": ["1,200.5", "2,400"]})
    result = run_workflow(frame, {"remove_duplicates": False})["dataframe"]
    assert result["code_like"].tolist() == ["0012", "0013"]
    assert result["revenue"].tolist() == ["$1.00", "$2.00"]
    assert result["decimal_comma"].tolist() == ["12,50", "13,50"]
    assert result["amount"].tolist() == [1200.5, 2400]

def test_api_persists_column_audit_and_rejects_unsafe_parameters():
    client = TestClient(api.app)
    upload = client.post("/api/upload", files={"file": ("test.csv", b"date,temperature\n03/05/2025,32 F\nbad,100 C\n", "text/csv")})
    key = upload.json()["dataset_id"]
    rules = [{"column": "date", "operation": "date", "parameters": {"date_order": "DMY"}},
             {"column": "temperature", "operation": "temperature", "parameters": {}}]
    result = client.post("/api/clean", json={"dataset_id": key, "column_rules": rules})
    assert result.status_code == 200
    assert result.json()["preview"][0]["temperature"] == "0 C"
    assert result.json()["column_audit"][0]["statistics"]["invalid"] == 1
    api.DATASETS.clear()
    saved = client.get(f"/api/jobs/{key}").json()["report"]
    assert saved["column_audit"]
    bad = client.post("/api/clean", json={"dataset_id": key, "column_rules": [
        {"column": "date", "operation": "date", "parameters": {"exec": "bad"}}]})
    assert bad.status_code == 400
    assert len(client.get("/api/standardizers").json()["standardizers"]) == len(REGISTRY)

def test_executor_rejects_unapproved_row_removal(monkeypatch):
    import backend.workflow as workflow
    monkeypatch.setitem(workflow.FUNCTION_REGISTRY, "trim_text",
                        lambda frame, config: (frame.iloc[:1].copy(), "unexpected deletion"))
    frame = pd.DataFrame({"name": ["Ada", "Bob"]})
    with pytest.raises(RuntimeError):
        workflow.run_workflow(frame, {})
    assert len(frame) == 2

def test_default_date_policy_is_validated_before_any_operation(monkeypatch):
    import backend.workflow as workflow
    called = []
    monkeypatch.setitem(workflow.FUNCTION_REGISTRY, "trim_text", lambda *args: called.append(True))
    with pytest.raises(ValueError):
        workflow.run_workflow(pd.DataFrame({"date": ["03/05/2025"]}),
                              {"date_order": "DMY", "target_date_format": "MM/DD/YYYY"})
    assert not called

def test_cooperative_timeout_does_not_commit_a_partial_column(monkeypatch):
    from backend.cleaning_layer import registry
    clock = iter([0, 16])
    monkeypatch.setattr(registry.time, "monotonic", lambda: next(clock))
    frame = pd.DataFrame({"x": [" a "]})
    with pytest.raises(CleaningRejected):
        clean_type(frame, "x", "text")
    assert frame.x.iloc[0] == " a "

def test_local_benchmark_keeps_its_explicit_ground_truth_policy(monkeypatch):
    from backend.benchmark import run_benchmark
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_MODEL", raising=False)
    result = run_benchmark()
    assert result["measurements"][0]["accuracy"] == 1
    assert result["measurements"][1]["status"] == "not_configured"

def test_duration_and_currency_reject_unsupported_precision():
    for operation, value in [("duration", "9" * 25 + "h"), ("currency", "$" + "9" * 25)]:
        result = clean_type(pd.DataFrame({"x": [value]}), "x", operation, **({"currency":"USD"} if operation=="currency" else {}))
        assert result.invalid_mask.iloc[0]
