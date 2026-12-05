"""Offline end-to-end demo against real temporary backend processes.

Run from the project root: .venv\\Scripts\\python.exe -m backend.demo
No cloud credentials are read; no existing server, port or dataset is changed.
"""
from __future__ import annotations

import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pandas as pd


@contextmanager
def server(root: Path, workspace: Path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ)
    env.update({
        "AGENTCLEAN_LOAD_ENV": "0", "AGENTCLEAN_PROVIDER": "mock",
        "AGENTCLEAN_RUNS_DIR": str(workspace / "runs"),
        "SUPABASE_URL": "", "SUPABASE_SECRET_KEY": "", "SUPABASE_SERVICE_ROLE_KEY": "",
        "OPENAI_API_KEY": "", "PYTHONDONTWRITEBYTECODE": "1",
    })
    # Running from a different directory also checks project-relative resources.
    with (workspace / "server.log").open("ab") as log:
        process = subprocess.Popen([
            sys.executable, "-B", "-m", "uvicorn", "backend.main:app",
            "--app-dir", str(root), "--host", "127.0.0.1", "--port", str(port),
            "--no-access-log",
        ], cwd=workspace, env=env, stdout=log, stderr=log,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=30, trust_env=False) as client:
                for _ in range(120):
                    if process.poll() is not None:
                        raise RuntimeError("Temporary backend exited before becoming ready.")
                    try:
                        if client.get("/api/runtime").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(.25)
                else:
                    raise RuntimeError("Temporary backend did not start within 30 seconds.")
                yield client
        finally:
            if process.poll() is None:
                if os.name == "nt":
                    # Windows venv launchers have a child interpreter; stop only this owned tree.
                    subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW, check=True)
                else:
                    process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def check(condition: bool, message: str):
    if not condition:
        raise RuntimeError(message)


def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory(prefix="agentclean-demo-") as directory:
        workspace = Path(directory)
        with server(root, workspace) as client:
            health = client.get("/api/health").json()
            check(health["persistence"] == "local", "Demo unexpectedly enabled cloud storage.")
            sample = client.get("/sample_data.csv")
            sample.raise_for_status()
            upload = client.post("/api/upload", files={"file": ("sample.csv", sample.content, "text/csv")})
            upload.raise_for_status()
            run_id = upload.json()["dataset_id"]
            before = upload.json()["profile"]["rows"]
            response = client.post("/api/clean/stream", json={"dataset_id": run_id})
            response.raise_for_status()
            events = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
            check(events[-1]["type"] == "done", "Stream did not finish.")
            check(not any(event["type"] == "error" for event in events), "Cleaning reported an error.")
            result = next(event["result"] for event in events if event["type"] == "result")
            export = client.get(f"/api/export/{run_id}?format=csv")
            export.raise_for_status()
            expected_csv = export.content
            after = result["profile"]["rows"]
            audit = result["report"]["column_audit"]
            unresolved = sum(item["statistics"]["invalid"] for item in audit)
            check(any(warning["code"] == "AMBIGUOUS_DATE" for item in audit for warning in item["warnings"]),
                  "The sample ambiguous date was not flagged.")
            check(result["report"]["usage"]["llm_calls"] == 0, "Demo used a real model.")
        # A fresh Python process has no in-memory dataset cache.
        with server(root, workspace) as client:
            report = client.get(f"/api/jobs/{run_id}")
            report.raise_for_status()
            check(report.json()["report"]["status"] == "cleaned", "Report did not survive restart.")
            export = client.get(f"/api/export/{run_id}?format=csv")
            export.raise_for_status()
            check(export.content == expected_csv, "CSV changed after backend restart.")
            excel = client.get(f"/api/export/{run_id}?format=xlsx")
            excel.raise_for_status()
            check(len(pd.read_excel(io.BytesIO(excel.content))) == after, "XLSX row count mismatch.")
            check((workspace / "runs" / run_id / "source.csv").read_bytes() == sample.content,
                  "Original file bytes changed.")
            check(client.get("/api/jobs").json()["jobs"][0]["id"] == run_id, "Saved history missing.")
    print(json.dumps({
            "result": "passed", "mode": "mock", "rows_before": before, "rows_after": after,
            "unresolved_values_flagged": unresolved,
            "trace_events": sum(event["type"] == "trace" for event in events),
            "csv_and_xlsx_download": "passed", "real_process_restart_recovery": "passed",
            "original_bytes_preserved": True, "llm_calls": 0,
            "temporary_files": "removed",
        }, indent=2))


if __name__ == "__main__":
    main()
