from datetime import UTC, datetime, timedelta
from typing import Annotated

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, HTTPException
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.db import DB, User
from app.schemas import Credentials, Registration, Token

hasher = PasswordHasher()
bearer = HTTPBearer(
    auto_error=False,
    description="Локально вставьте access_token из POST /auth/login без префикса Bearer.",
)
cloud_jwt = APIKeyHeader(
    name="X-MutualMatch-Token",
    scheme_name="MutualMatchJWT",
    auto_error=False,
    description="Для Yandex Cloud вставьте access_token без префикса Bearer.",
)
secret = settings.jwt_secret.get_secret_value()


def create_user(db: DB, data: Registration) -> User:
    user = User(
        username=data.username,
        password_hash=hasher.hash(data.password.get_secret_value()),
        profile=data.profile.model_dump(),
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(400, "Логин уже занят") from exc
    return user


def unauthorized() -> HTTPException:
    return HTTPException(
        401, "Неверные данные входа или токен", headers={"WWW-Authenticate": "Bearer"}
    )


def login(db: DB, data: Credentials) -> Token:
    user = db.scalar(select(User).where(User.username == data.username))
    if user is None:
        raise unauthorized()
    try:
        hasher.verify(user.password_hash, data.password.get_secret_value())
    except VerifyMismatchError as exc:
        raise unauthorized() from exc
    return issue_token(user)


def issue_token(user: User) -> Token:
    lifetime = timedelta(minutes=settings.token_minutes)
    token = jwt.encode(
        {"sub": str(user.id), "exp": datetime.now(UTC) + lifetime}, secret, algorithm="HS256"
    )
    return Token(access_token=token, expires_in=int(lifetime.total_seconds()))


def current_user(
    db: DB,
    auth: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    cloud_token: Annotated[str | None, Depends(cloud_jwt)],
) -> User:
    if auth is not None and cloud_token is not None:
        raise unauthorized()
    token = auth.credentials if auth is not None else cloud_token
    if not token:
        raise unauthorized()
    try:
        claims = jwt.decode(
            token, secret, algorithms=["HS256"], options={"require": ["exp", "sub"]}
        )
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise unauthorized() from exc
    user = db.get(User, user_id)
    if user is None:
        raise unauthorized()
    return user


CurrentUser = Annotated[User, Depends(current_user)]
