"""Функции препроцессинга из ML.ipynb. Их имена сохранены в pickle."""

from typing import Self

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

MODEL_INTERESTS = ("tv", "movies", "tvsports")

QUALITY_COLUMNS = {
    "attractive": ("attractive_partner", "attractive_o"),
    "sincere": ("sincere_partner", "sinsere_o"),
    "intelligence": ("intelligence_partner", "intelligence_o"),
    "funny": ("funny_partner", "funny_o"),
    "ambition": ("ambition_partner", "ambitous_o"),
    "shared_interests": ("shared_interests_partner", "shared_interests_o"),
}


def add_interest_gaps(X: pd.DataFrame) -> pd.DataFrame:
    """Добавим абсолютные разности увлечений участников"""
    result = X.copy()

    for col in MODEL_INTERESTS:
        result[f"{col}_gap"] = (result[col] - result[f"{col}_partner"]).abs()

    return result


def add_mutual_mins(X: pd.DataFrame) -> pd.DataFrame:
    """Добавим минимальные взаимные оценки по шести качествам"""
    result = X.copy()

    for quality, (a, b) in QUALITY_COLUMNS.items():
        result[f"{quality}_mutual_min"] = X[[a, b]].min(axis=1, skipna=False)

    return result


def add_mutual_high_count(X: pd.DataFrame, threshold: int = 7) -> pd.DataFrame:
    """
    Посчитаем число качеств, которым обе стороны поставили не меньше заданного порога.
    При отсутствии хотя бы одной оценки оставим пропуск
    """
    result = X.copy()

    rating_cols = [col for pair in QUALITY_COLUMNS.values() for col in pair]

    complete = X[rating_cols].notna().all(axis=1)

    mutual_high = pd.DataFrame(
        {
            quality: X[a].ge(threshold) & X[b].ge(threshold)
            for quality, (a, b) in QUALITY_COLUMNS.items()
        }
    )

    result["mutual_high_count"] = mutual_high.sum(axis=1).where(complete).astype(float)

    return result


class FrequencyEncoder(TransformerMixin, BaseEstimator):  # type: ignore[misc]
    def fit(self, X: np.ndarray, y: object = None) -> Self:
        frame = pd.DataFrame(X)

        self.frequencies_ = [
            frame[col].value_counts(normalize=True).to_dict() for col in frame.columns
        ]

        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        frame = pd.DataFrame(X)

        encoded = pd.DataFrame(index=frame.index)

        for i, col in enumerate(frame.columns):
            encoded[col] = frame[col].map(self.frequencies_[i]).fillna(0)

        return np.asarray(encoded, dtype=float)


MIN_COLUMNS = [f"{quality}_mutual_min" for quality in QUALITY_COLUMNS]
CAT_COLUMNS = ["gender", "race", "race_o", "field_group"]


def build_model() -> Pipeline:
    numeric = MIN_COLUMNS + [f"{name}_gap" for name in MODEL_INTERESTS] + ["mutual_high_count"]
    return Pipeline(
        [
            ("mins", FunctionTransformer(add_mutual_mins)),
            ("gaps", FunctionTransformer(add_interest_gaps)),
            ("high", FunctionTransformer(add_mutual_high_count)),
            (
                "preprocessing",
                ColumnTransformer(
                    [
                        (
                            "numeric",
                            Pipeline(
                                [
                                    ("imputer", SimpleImputer(strategy="median")),
                                    ("scaler", StandardScaler()),
                                ]
                            ),
                            numeric,
                        ),
                        (
                            "categorical",
                            Pipeline(
                                [
                                    (
                                        "imputer",
                                        SimpleImputer(
                                            strategy="constant",
                                            fill_value="NA",
                                            missing_values=pd.NA,
                                        ),
                                    ),
                                    ("encoder", FrequencyEncoder()),
                                    ("scaler", StandardScaler()),
                                ]
                            ),
                            CAT_COLUMNS,
                        ),
                    ]
                ),
            ),
            ("model", LogisticRegression(max_iter=5000)),
        ]
    )
