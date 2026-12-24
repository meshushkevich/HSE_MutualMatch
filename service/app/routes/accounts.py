from fastapi import APIRouter

from app import security
from app.db import DB, User
from app.schemas import Account, Credentials, Error, Profile, Registration, Token
from app.security import CurrentUser

router = APIRouter(tags=["Аккаунт"])


def account(user: User) -> Account:
    return Account(id=user.id, username=user.username, profile=Profile.model_validate(user.profile))


@router.post(
    "/auth/register",
    status_code=201,
    summary="Создать аккаунт с анкетой",
    responses={400: {"model": Error}},
)
def register(data: Registration, db: DB) -> Account:
    return account(security.register(db, data))


@router.post("/auth/login", summary="Получить JWT", responses={401: {"model": Error}})
def login(data: Credentials, db: DB) -> Token:
    return security.login(db, data)


@router.get("/me", summary="Посмотреть свою анкету", responses={401: {"model": Error}})
def me(user: CurrentUser) -> Account:
    return account(user)


@router.put("/me", summary="Заменить свою анкету", responses={401: {"model": Error}})
def update(profile: Profile, user: CurrentUser, db: DB) -> Account:
    user.profile = profile.model_dump()
    db.commit()
    return account(user)
