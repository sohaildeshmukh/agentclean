import numpy as np
import pandas as pd
from fastapi.testclient import TestClient
from backend import main
from backend.workflow import cap_outliers


def test_review_tracks_original_rows_after_deduplication():
    client = TestClient(main.app)
    raw = b"amount,account_id\n1,1\n1,1\n2,2\n3,3\n4,4\n100,100\n"
    run = client.post("/api/upload", files={"file": ("sample.csv", raw, "text/csv")}).json()["dataset_id"]
    path = f"/api/datasets/{run}/outliers"
    original = client.get(path, params={"column":"amount"}).json()
    assert original["cleaned"] is None
    assert original["original"]["examples"][0]["row"] == 6
    assert client.post("/api/clean", json={"dataset_id":run,"remove_duplicates":True}).status_code == 200
    main.DATASETS.clear()
    review = client.get(path, params={"column":"amount"}).json()
    assert review["cleaned"]["examples"] == [{"row":5,"source_row":6,"value":100}]
    assert client.get(path, params={"column":"account_id"}).json()["original"]["count"] is None
    assert client.get(path, params={"column":"typo"}).status_code == 400


def test_capping_preserves_infinity_identifiers_and_original():
    frame = pd.DataFrame({"price":[1.,2.,3.,4.,100.,np.inf], "account_id":[1,2,3,4,100,101]})
    after, _ = cap_outliers(frame, {})
    assert after.price.iloc[4] == 7
    assert np.isinf(after.price.iloc[5])
    assert after.account_id.equals(frame.account_id)
    assert frame.price.iloc[4] == 100

