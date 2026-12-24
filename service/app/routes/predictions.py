from typing import Annotated

from fastapi import APIRouter, Path, Query
from sqlalchemy import delete, select

from app import matching, model
from app.db import DB, Prediction
from app.schemas import Deleted, Error, Pair, Recommendation, Result, SavedPair, Scores
from app.security import CurrentUser

router = APIRouter(
    tags=["Подбор"], responses={401: {"model": Error, "description": "Требуется JWT"}}
)
partner_errors: dict[int | str, dict[str, object]] = {
    400: {"model": Error, "description": "Выбран свой аккаунт или не хватает оценок"},
    404: {"model": Error, "description": "Участник не найден"},
}
Limit = Annotated[int, Query(ge=1, le=100)]


@router.get("/recommendations", summary="Получить список кандидатов")
def recommendations(user: CurrentUser, db: DB, limit: Limit = 10) -> list[Recommendation]:
    """Все пары отсортированы по сходству интересов. Прогноз выводится отдельно."""
    return matching.recommendations(db, user, limit)


@router.put(
    "/ratings/{partner_id}",
    summary="Оценить участника или изменить оценку",
    responses=partner_errors,
)
def rate(
    partner_id: Annotated[int, Path(gt=0)], scores: Scores, user: CurrentUser, db: DB
) -> SavedPair:
    matching.rate(db, user, partner_id, scores)
    return SavedPair(partner_id=partner_id)


@router.post("/forward", summary="Рассчитать и сохранить прогноз", responses=partner_errors)
def forward(data: Pair | SavedPair, user: CurrentUser, db: DB) -> Result:
    """Передайте две анкеты и взаимные оценки либо только partner_id для уже оценённой пары.
    В историю попадёт результат текущего пользователя без сырых анкет и оценок."""
    if isinstance(data, SavedPair):
        partner_id = data.partner_id
        pair = matching.saved_pair(db, user, partner_id)
    else:
        partner_id = None
        pair = data
    entry = Prediction(
        user_id=user.id,
        partner_id=partner_id,
        probability=model.predict([pair])[0],
        model_version=model.VERSION,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return Result.model_validate(entry)


@router.get("/history", summary="Мои прогнозы, от новых к старым")
def history(
    user: CurrentUser, db: DB, limit: Limit = 20, offset: Annotated[int, Query(ge=0)] = 0
) -> list[Result]:
    query = select(Prediction).where(Prediction.user_id == user.id).order_by(Prediction.id.desc())
    return [Result.model_validate(p) for p in db.scalars(query.offset(offset).limit(limit))]


@router.delete("/history", summary="Удалить только мои прогнозы")
def clear_history(user: CurrentUser, db: DB) -> Deleted:
    result = db.execute(
        delete(Prediction).where(Prediction.user_id == user.id).returning(Prediction.id)
    )
    count = len(result.all())
    db.commit()
    return Deleted(deleted=count)
