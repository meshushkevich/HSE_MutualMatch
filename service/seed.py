"""Демо-анкеты по 17 интересам из Speed Dating."""

import argparse
import hashlib
import secrets

import pandas as pd
from app.db import User, engine
from app.schemas import Profile
from app.security import hasher
from sqlalchemy import select
from sqlalchemy.orm import Session

from scripts.generate_splits import INTEREST_COLUMNS, _load_data


def import_profiles(db: Session, source: pd.DataFrame, limit: int) -> int:
    columns = list(INTEREST_COLUMNS)
    data = source[columns].apply(pd.to_numeric, errors="coerce")
    valid = (data >= 0) & (data <= 10) & (data % 1 == 0)
    rows = data.loc[valid.all(axis=1)].astype(int).drop_duplicates()
    existing = set(db.scalars(select(User.username)))
    added = 0
    for values in rows.head(limit).itertuples(index=False, name=None):
        # Один и тот же набор интересов получает один логин при повторной загрузке.
        code = hashlib.sha256(bytes(values)).hexdigest()[:16]
        username = f"demo_{code}"
        if username in existing:
            continue
        profile = Profile.model_validate(dict(zip(columns, values, strict=True)))
        db.add(
            User(
                username=username,
                profile=profile.model_dump(),
                password_hash=hasher.hash(secrets.token_urlsafe(32)),
            )
        )
        added += 1
    db.commit()
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--limit", type=int, default=20, help="Сколько разных наборов интересов взять"
    )
    parser.add_argument("--if-needed", action="store_true")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit должен быть положительным")
    with Session(engine) as db:
        if (
            args.if_needed
            and db.scalar(
                select(User.id).where(User.username.startswith("demo_", autoescape=True)).limit(1)
            )
            is not None
        ):
            print("Демоанкеты уже загружены")
            return
        count = import_profiles(db, _load_data(), args.limit)
    print(f"Добавлено анкет: {count}")


if __name__ == "__main__":
    main()
