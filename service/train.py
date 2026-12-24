"""Обучение на локальном Speed Dating с тем же разбиением, что в ML.ipynb."""

import pickle
from pathlib import Path

from mutualmatch import build_model
from sklearn.metrics import auc, precision_recall_curve, roc_auc_score
from sklearn.pipeline import Pipeline

from scripts.generate_splits import PairSample, get_sample

MODEL_PATH = Path(__file__).resolve().parent / "app" / "mutualmatch.pkl"


def evaluate(sample: PairSample) -> Pipeline:
    train, valid = sample.train, sample.valid
    model = build_model()
    model.fit(train.drop(columns="match"), train["match"])
    probabilities = model.predict_proba(valid.drop(columns="match"))[:, 1]
    precision, recall, _ = precision_recall_curve(valid["match"], probabilities)
    print(f"PR-AUC: {auc(recall, precision):.6f}")
    print(f"ROC-AUC: {roc_auc_score(valid['match'], probabilities):.6f}")

    return model


def main() -> None:
    sample = get_sample(seed=42)
    print(f"Train: {len(sample.train)}, valid: {len(sample.valid)}, test: {len(sample.test)}")
    model = evaluate(sample)

    # Сохраняем преобразования признаков вместе с весами классификатора.
    temporary = MODEL_PATH.with_suffix(".tmp")
    with temporary.open("wb") as file:
        pickle.dump(model, file, protocol=pickle.HIGHEST_PROTOCOL)
    temporary.replace(MODEL_PATH)
    print(f"Модель сохранена в {MODEL_PATH}")


if __name__ == "__main__":
    main()
