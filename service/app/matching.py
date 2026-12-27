from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app import model
from app.db import Rating, User
from app.schemas import Interests, Pair, Profile, Recommendation, Scores
from scripts.generate_splits import INTEREST_COLUMNS


def get_partner(db: Session, user: User, partner_id: int) -> User:
    if user.id == partner_id:
        raise HTTPException(400, "Нельзя выбрать себя")
    partner = db.get(User, partner_id)
    if partner is None:
        raise HTTPException(404, "Участник не найден")
    return partner


def rate(db: Session, user: User, partner_id: int, scores: Scores) -> None:
    get_partner(db, user, partner_id)
    db.merge(Rating(author_id=user.id, partner_id=partner_id, scores=scores.model_dump()))
    db.commit()


def make_pair(user: User, partner: User, mine: Rating, theirs: Rating) -> Pair:
    return Pair(
        me=Profile.model_validate(user.profile),
        partner=Profile.model_validate(partner.profile),
        my_scores=Scores.model_validate(mine.scores),
        partner_scores=Scores.model_validate(theirs.scores),
    )


def saved_pair(db: Session, user: User, partner_id: int) -> Pair:
    partner = get_partner(db, user, partner_id)
    mine = db.get(Rating, (user.id, partner.id))
    theirs = db.get(Rating, (partner.id, user.id))
    if mine is None or theirs is None:
        raise HTTPException(400, "Для прогноза нужны оценки обоих участников")
    return make_pair(user, partner, mine, theirs)


def similarity(a: Interests, b: Interests) -> tuple[float, int]:
    """Учитываем только совместно заполненные поля. Три обязательны."""
    gaps = []
    for name in INTEREST_COLUMNS:
        left, right = getattr(a, name), getattr(b, name)
        if left is not None and right is not None:
            gaps.append(abs(left - right))
    return round(1 - sum(gaps) / (10 * len(gaps)), 4), len(gaps)


def recommendations(db: Session, user: User, limit: int) -> list[Recommendation]:
    # Две выборки для всей группы, один вызов модели для всех взаимных оценок.
    ratings = db.scalars(
        select(Rating).where(or_(Rating.author_id == user.id, Rating.partner_id == user.id))
    )
    lookup = {(r.author_id, r.partner_id): r for r in ratings}
    partners = db.scalars(select(User).where(User.id != user.id).order_by(User.id))
    me = Profile.model_validate(user.profile)
    pairs: list[Pair] = []
    rated: list[Recommendation] = []
    new: list[Recommendation] = []
    for partner in partners:
        mine = lookup.get((user.id, partner.id))
        theirs = lookup.get((partner.id, user.id))
        interests = Interests.model_validate(
            {k: partner.profile.get(k) for k in Interests.model_fields}
        )
        score, count = similarity(me, interests)
        item = Recommendation(
            partner_id=partner.id,
            username=partner.username,
            interests=interests,
            similarity=score,
            compared_interests=count,
            probability=None,
            basis="interests",
            rated_by_me=mine is not None,
        )
        if mine and theirs:
            pairs.append(make_pair(user, partner, mine, theirs))
            rated.append(item)
        else:
            new.append(item)
    for item, probability in zip(rated, model.predict(pairs), strict=True):
        item.basis = "model"
        item.probability = probability
    candidates = new + rated
    candidates.sort(key=lambda r: (-r.similarity, -r.compared_interests, r.partner_id))
    return candidates[:limit]
