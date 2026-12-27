from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, SecretStr

Score = Annotated[int, Field(strict=True, ge=0, le=10, examples=[7])]
Study = Literal[
    "social_sciences_law",
    "business_finance_economics",
    "humanities_arts",
    "education",
    "natural_sciences",
    "stem_engineering_math",
    "medicine_health",
    "other",
    "unknown",
]
Race = Literal[
    "european/caucasian-american",
    "asian/pacific islander/asian-american",
    "latino/hispanic american",
    "black/african american",
    "other",
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Interests(Input):
    """17 интересов от 0 до 10. Укажите хотя бы tv, movies и tvsports."""

    tv: Score
    movies: Score
    tvsports: Score
    sports: Score | None = None
    exercise: Score | None = None
    dining: Score | None = None
    museums: Score | None = None
    art: Score | None = None
    hiking: Score | None = None
    gaming: Score | None = None
    clubbing: Score | None = None
    reading: Score | None = None
    theater: Score | None = None
    concerts: Score | None = None
    music: Score | None = None
    shopping: Score | None = None
    yoga: Score | None = None


class Profile(Interests):
    """Категории соответствуют исходному датасету. Необязательные поля можно пропустить."""

    field_group: Study = "unknown"
    gender: Literal["female", "male"] | None = None
    race: Race | None = None


class Credentials(Input):
    username: str = Field(pattern=r"^[a-zA-Z0-9_]{3,32}$", examples=["alex"])
    password: SecretStr = Field(min_length=8, max_length=128)


class Registration(Credentials):
    profile: Profile


class Account(BaseModel):
    id: int
    username: str
    profile: Profile


class Token(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Срок действия в секундах")


class Scores(Input):
    """Оценки партнёра после знакомства от 0 до 10."""

    attractive: Score
    sincere: Score
    intelligence: Score
    funny: Score
    ambition: Score
    shared_interests: Score


class Pair(Input):
    """Одна встреча с точки зрения первого участника."""

    me: Profile
    partner: Profile
    my_scores: Scores = Field(description="Как я оценил партнёра")
    partner_scores: Scores = Field(description="Как партнёр оценил меня")


class SavedPair(Input):
    """Использовать сохранённые анкеты и две встречные оценки."""

    partner_id: PositiveInt


class Recommendation(BaseModel):
    partner_id: int
    username: str
    interests: Interests
    compared_interests: int
    similarity: float = Field(ge=0, le=1, description="Сходство интересов")
    probability: float | None = Field(ge=0, le=1, description="Прогноз модели при взаимных оценках")
    basis: Literal["model", "interests"]
    rated_by_me: bool


class SignupSession(BaseModel):
    account: Account
    token: Token
    recommendations: list[Recommendation]


class Result(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    partner_id: int | None
    probability: float = Field(ge=0, le=1, description="Вероятность match по модели")
    model_version: str
    created_at: datetime


class Deleted(BaseModel):
    deleted: int


class Info(BaseModel):
    description: str
    model: str
    version: str
    features: int
    limitations: str


class Health(BaseModel):
    status: Literal["ok"] = "ok"


class Metrics(BaseModel):
    calls: int
    errors: int
    window_size: int
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None


class Stats(BaseModel):
    all_requests: Metrics
    forward: Metrics


class Error(BaseModel):
    detail: str
