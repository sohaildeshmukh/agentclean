"""Keep all automated checks offline and separate from user run files."""
import os

# Set before test modules import the application.
os.environ["AGENTCLEAN_LOAD_ENV"] = "0"

import pytest


@pytest.fixture(autouse=True)
def isolated_workspace(tmp_path, monkeypatch):
    import backend.main as api
    from backend.core.workspace import RunWorkspace
    monkeypatch.setattr(api, "WORKSPACE", RunWorkspace(tmp_path / "runs"))
    monkeypatch.setattr(api, "STORE", None)
    monkeypatch.setattr(api, "STORE_CONFIG_ERROR", False)
    api.DATASETS.clear()
    yield
    api.DATASETS.clear()
