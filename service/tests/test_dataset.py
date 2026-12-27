from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pandas as pd
import pytest
from app.db import User, engine
from fastapi.testclient import TestClient
from seed import import_profiles
from sqlalchemy import select
from sqlalchemy.orm import Session

from scripts import generate_splits
from scripts.generate_splits import INTEREST_COLUMNS, _load_data, get_sample


def test_split() -> None:
    sample = get_sample(seed=42)
    assert (len(sample.train), len(sample.valid), len(sample.test)) == (5862, 1262, 1254)
    for col in INTEREST_COLUMNS:
        assert col in sample.train and col + "_partner" in sample.train


def test_seed(client: TestClient) -> None:
    rows = [[3] * 17, [3] * 17, [3] * 16 + [5], [11] * 17]
    data = pd.DataFrame(rows, columns=INTEREST_COLUMNS)
    with Session(engine) as db:
        assert import_profiles(db, data, 20) == 2
        assert import_profiles(db, data, 20) == 0
        profiles = db.scalars(select(User.profile).where(User.username.startswith("demo_")))
        assert {p["yoga"] for p in profiles} == {3, 5}


def test_data_source(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(generate_splits, "PROJECT_ROOT", tmp_path)
    local_file = tmp_path / "speed-dating.csv"
    frame = pd.DataFrame(dict.fromkeys(generate_splits.FEATURE_COLUMNS, 1), index=[0, 1, 2])
    frame["wave"] = [1, 2, 3]
    frame["match"] = [0, 1, 0]
    content = frame.to_csv(index=False).encode()
    with patch.object(generate_splits, "urlopen", return_value=BytesIO(content)) as fetch:
        local_file.write_bytes(content)
        assert _load_data()["match"].tolist() == [0, 1, 0]
        fetch.assert_not_called()
        local_file.unlink()
        assert _load_data()["match"].tolist() == [0, 1, 0]
        fetch.assert_called_once_with(generate_splits.DATA_URL, timeout=60)
        assert not local_file.exists()
