from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app import model, stats
from app.db import DB, Prediction, Rating, User
from app.routes import accounts, predictions
from app.schemas import Error, Health, Info, Stats

app = FastAPI(
    title="MutualMatch",
    version="1.0.0",
    description="""
1. Создайте анкету через **POST /auth/register**.
2. Передайте логин и пароль в **POST /auth/login**.
3. Нажмите **Authorize** и выберите только одну схему. Вставьте `access_token` без префикса
   `Bearer`, подтвердите вход и закройте окно.
   - **Yandex Cloud** — выберите **MutualMatchJWT**. Swagger передаст токен в заголовке
     `X-MutualMatch-Token`. Заголовок `Authorization` в облаке используется для Yandex IAM.
   - **Локальный запуск** — выберите **HTTPBearer**. Swagger добавит `Bearer` автоматически.
4. Для прогноза откройте **POST /forward**. Для подбора начните с **GET /recommendations**.
""",
)
app.middleware("http")(stats.measure)
app.include_router(accounts.router)
app.include_router(predictions.router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # Не возвращаем введённые пароли и анкеты в тексте ошибки.
    details = [{key: e[key] for key in ("loc", "msg", "type")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": details})


@app.get("/info", summary="Назначение и ограничения модели")
def info() -> Info:
    return Info(
        description="Подбор по интересам и оценка вероятности взаимного решения после встречи.",
        model="Logistic Regression",
        version=model.VERSION,
        features=int(model.pipeline["model"].n_features_in_),
        limitations="Speed Dating. Нужны оценки обеих сторон. Не измеряет совместимость.",
    )


@app.get("/health", summary="Готовность базы и модели", responses={503: {"model": Error}})
def health(db: DB) -> Health:
    try:
        for table in (User, Rating, Prediction):
            db.execute(select(table).limit(0))
    except SQLAlchemyError as exc:
        raise HTTPException(503, "База недоступна или миграции не применены") from exc
    if not hasattr(model.pipeline["model"], "coef_"):
        raise HTTPException(503, "Модель не обучена")
    return Health()


@app.get("/stats", summary="Статистика процесса с момента запуска")
async def statistics() -> Stats:
    """Квантили времени до формирования ответа в мс по последним 1000 запросам.
    Ошибки включают все ответы с кодом от 400."""
    return Stats(all_requests=stats.all_requests.snapshot(), forward=stats.forward.snapshot())
