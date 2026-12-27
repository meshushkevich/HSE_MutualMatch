import pickle
from pathlib import Path

import pandas as pd
from mutualmatch import MODEL_INTERESTS, QUALITY_COLUMNS

from app.schemas import Pair

VERSION = "logreg-14-v1"
with Path(__file__).with_name("mutualmatch.pkl").open("rb") as file:
    pipeline = pickle.load(file)


def model_row(pair: Pair) -> dict[str, object]:
    """Восстанавливаем 22 колонки исходной встречи, включая опечатки датасета."""
    row: dict[str, object] = {
        "gender": pair.me.gender or "unknown",
        "race": pair.me.race or "NA",
        "race_o": pair.partner.race or "NA",
        "field_group": pair.me.field_group,
    }
    for interest in MODEL_INTERESTS:
        a = getattr(pair.me, interest)
        b = getattr(pair.partner, interest)
        row[interest] = float("nan") if a is None else a
        row[interest + "_partner"] = float("nan") if b is None else b
    for quality, (mine, theirs) in QUALITY_COLUMNS.items():
        row[mine] = getattr(pair.my_scores, quality)
        row[theirs] = getattr(pair.partner_scores, quality)
    return row


def predict(pairs: list[Pair]) -> list[float]:
    if not pairs:
        return []
    frame = pd.DataFrame([model_row(pair) for pair in pairs])
    return [float(p) for p in pipeline.predict_proba(frame)[:, 1]]
