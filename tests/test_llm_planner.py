import json

import httpx
import pytest
from fastapi.testclient import TestClient
from backend import main, llm_planner


@pytest.fixture
def planner(monkeypatch):
    monkeypatch.setenv("AGENTCLEAN_ENABLE_LLM_PLANNER", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("AGENTCLEAN_PLANNER_MODEL", "test-model")
    monkeypatch.delenv("OPENAI_INPUT_COST_PER_MILLION", raising=False)
    monkeypatch.delenv("OPENAI_OUTPUT_COST_PER_MILLION", raising=False)
    answer = {"operations": [{"operation": "standardize_columns", "parameters": {"rules": [
        {"column": "joined", "operation": "date", "parameters": {"target_format": "DD/MM/YYYY"}}]}}],
        "explanation": "Format joined dates; preserve ambiguous input.", "review_notes": ["Review price outliers in Analysis."]}
    calls = []
    def post(payload):
        calls.append(payload)
        url = "https://api.openai.com/v1/chat/completions"
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "model":"test-model", "choices":[{"finish_reason":"stop","message":{"content":json.dumps(answer)}}],
            "usage":{"prompt_tokens":100,"completion_tokens":40}})
    monkeypatch.setattr(llm_planner, "_send_request", post)
    # TestClient uses an overridden post; external provider traffic alone is intercepted.
    return answer, calls


def upload(client):
    response = client.post("/api/upload", files={"file":("data.csv",
        b"joined,private_note\n2025-01-02,DO_NOT_SEND_THIS_CELL\n2025-01-02,DO_NOT_SEND_THIS_CELL\n", "text/csv")})
    assert response.status_code == 200
    return response.json()["dataset_id"]


def test_approved_model_plan_executes_exactly_once_and_persists(planner):
    answer, calls = planner
    client = TestClient(main.app)
    run = upload(client)
    options = {"dataset_id":run,"goal":"Format joined to DD/MM/YYYY and flag outliers",
               "planner_mode":"openai","workflow_mode":"automatic"}
    assert client.post("/api/clean",json=options).status_code == 409
    preview = client.post(f"/api/datasets/{run}/plan",json=options)
    assert preview.status_code == 200, preview.text
    plan = preview.json()
    assert "DO_NOT_SEND_THIS_CELL" not in json.dumps(calls)
    assert plan["planning"]["api_cost_usd"] is None
    token = plan["token"]
    assert client.post("/api/clean",json={**options,"goal":"other","confirmed_plan_hash":token}).status_code == 409
    stream = client.post("/api/clean/stream",json={**options,"confirmed_plan_hash":token})
    events = [json.loads(line[6:]) for line in stream.text.splitlines() if line.startswith("data: ")]
    result = next(e["result"] for e in events if e["type"] == "result")
    assert result["preview"][0]["joined"] == "02/01/2025"
    assert result["profile"]["rows"] == 2  # default duplicate-removal settings were not executed
    assert len(calls) == 1
    assert result["report"]["planning"]["input_tokens"] == 100
    assert client.post("/api/clean",json={**options,"confirmed_plan_hash":token}).status_code == 409
    main.DATASETS.clear()
    assert client.get(f"/api/datasets/{run}").json()["report"]["planning"]["model"] == "test-model"
    assert b"02/01/2025" in client.get(f"/api/export/{run}?format=csv").content


@pytest.mark.parametrize("operations",[
    [{"operation":"exec","parameters":{"code":"print(1)"}}],
    [{"operation":"trim_text","parameters":{"exclude_columns":["missing-column"]}}],
    [{"operation":"standardize_columns","parameters":{"rules":[{"column":"joined","operation":"date","parameters":{"bogus":True}}]}}],
])
def test_invalid_model_plans_are_rejected(planner, operations):
    answer, _ = planner
    answer["operations"] = operations
    client = TestClient(main.app)
    run = upload(client)
    response = client.post(f"/api/datasets/{run}/plan",json={"goal":"clean","planner_mode":"openai"})
    assert response.status_code == 502
    assert main.DATASETS[run]["cleaned"] is None
    assert run not in main.ACTIVE_RUNS


def test_provider_failure_is_sanitized_and_unlocks(planner, monkeypatch):
    client = TestClient(main.app)
    run = upload(client)
    def fail(*args, **kwargs):
        raise httpx.ReadTimeout("secret provider diagnostic")
    monkeypatch.setattr(llm_planner,"_send_request",fail)
    response = client.post(f"/api/datasets/{run}/plan",json={"goal":"clean","planner_mode":"openai"})
    assert response.status_code == 502
    assert "secret" not in response.text
    assert run not in main.ACTIVE_RUNS


def test_disabled_planner_and_request_injection(monkeypatch):
    monkeypatch.setenv("AGENTCLEAN_ENABLE_LLM_PLANNER","false")
    client = TestClient(main.app)
    run = upload(client)
    assert client.post(f"/api/datasets/{run}/plan",json={"goal":"clean","planner_mode":"openai"}).status_code == 502
    assert client.post("/api/clean",json={"dataset_id":run,"_approved_plan":[]}).status_code == 422

