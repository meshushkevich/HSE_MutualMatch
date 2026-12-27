"""Запуск из service: streamlit run ui.py."""

import json
import os
from contextlib import suppress
from html import escape
from pathlib import Path
from threading import Thread
from typing import Any, get_args

import httpx
import streamlit as st
from app.schemas import Race, Study

# Keep local runs local. Only this Community Cloud checkout defaults to the hosted API.
CLOUD_UI = Path("/mount/src/hse_mutualmatch/service/ui.py")
CLOUD_API = "https://bba46tio1lksim542tmh.containers.yandexcloud.net"
DEFAULT_API = CLOUD_API if Path(__file__).resolve() == CLOUD_UI else "http://127.0.0.1:8000"
API = os.getenv("API_URL", DEFAULT_API).rstrip("/")
INTERESTS = {
    "tv": "ТВ",
    "movies": "Кино",
    "tvsports": "Спортивные трансляции",
    "sports": "Спорт",
    "exercise": "Тренировки",
    "hiking": "Походы",
    "yoga": "Йога",
    "museums": "Музеи",
    "art": "Искусство",
    "theater": "Театр",
    "concerts": "Концерты",
    "music": "Музыка",
    "dining": "Рестораны",
    "gaming": "Игры",
    "clubbing": "Клубы",
    "reading": "Чтение",
    "shopping": "Шопинг",
}
SCORES = {
    "attractive": "Привлекательность",
    "sincere": "Искренность",
    "intelligence": "Интеллект",
    "funny": "Чувство юмора",
    "ambition": "Амбициозность",
    "shared_interests": "Общие интересы",
}
STUDIES = dict(
    zip(
        get_args(Study),
        [
            "Общество и право",
            "Экономика и бизнес",
            "Гуманитарные науки и искусство",
            "Образование",
            "Естественные науки",
            "Техника и математика",
            "Медицина",
            "Другое",
            "Не указано",
        ],
        strict=True,
    )
)
state = st.session_state
ASSETS = Path(__file__).with_name(".streamlit")
LOGO = '<div class="mm-logo"><span class="mm-mark">♥</span> MutualMatch</div>'


@st.cache_resource(ttl=120, show_spinner=False)
def prepare_api() -> Thread:
    """Overlap a cold start with filling out the form. Never share user data."""

    def warm() -> None:
        with suppress(httpx.RequestError):
            httpx.get(CLOUD_API + "/health", timeout=25)

    thread = Thread(target=warm, daemon=True)
    thread.start()
    return thread


def logout() -> None:
    state.clear()
    st.rerun()


def api(method: str, path: str, body: object = None) -> Any:
    headers = {}
    if "token" in state:
        if API == CLOUD_API:
            headers["X-MutualMatch-Token"] = state.token
        else:
            headers["Authorization"] = f"Bearer {state.token}"
    try:
        response = httpx.request(
            method, API + path, json=body, headers=headers, timeout=httpx.Timeout(35, connect=10)
        )
    except httpx.RequestError:
        st.error("Не удалось связаться с FastAPI. Проверь запуск сервера и обнови страницу.")
        st.stop()
    if response.status_code == 401 and "token" in state:
        state.clear()
        state.notice = "Сессия истекла. Войди ещё раз."
        st.rerun()
    if response.is_error:
        try:
            detail = response.json().get("detail")
        except ValueError:
            detail = None
        if isinstance(detail, list):
            detail = "Проверь анкету, логин и длину пароля (8–128 символов)."
        st.error(detail or f"Ошибка сервера ({response.status_code})")
        st.stop()
    return response.json()


def profile_fields(profile: dict[str, Any]) -> dict[str, Any]:
    st.subheader("Мои интересы")
    st.caption("0 — совсем не интересует · 10 — очень нравится")
    cols = st.columns(3)
    values: dict[str, Any] = {}
    for i, (key, title) in enumerate(INTERESTS.items()):
        default = profile.get(key, 5)
        column = cols[i % 3]
        if profile:
            values[key] = column.number_input(title, 0, 10, value=default, step=1, key="my_" + key)
        else:
            values[key] = column.slider(title, 0, 10, value=5, key="new_" + key)
    with st.expander("Дополнительные сведения для прогноза"):
        fields = list(STUDIES)
        values["field_group"] = st.selectbox(
            "Направление обучения",
            fields,
            index=fields.index(profile.get("field_group", "unknown")),
            format_func=lambda field: STUDIES[field],
        )
        genders = {"": "Не указано", "female": "Женский", "male": "Мужской"}
        values["gender"] = st.selectbox(
            "Пол",
            list(genders),
            index=list(genders).index(profile.get("gender") or ""),
            format_func=lambda gender: genders[gender],
        )
        values["gender"] = values["gender"] or None
        races = [None, *get_args(Race)]
        values["race"] = st.selectbox(
            "Этническая категория из датасета",
            races,
            index=races.index(profile.get("race")),
            format_func=lambda v: v or "Не указано",
        )
    return values


def auth() -> None:
    if API == CLOUD_API:
        prepare_api()
    logo, switch = st.columns([1.2, 1])
    logo.html(LOGO)
    register = (
        switch.radio(
            "Аккаунт", ["Вход", "Регистрация"], horizontal=True, label_visibility="collapsed"
        )
        == "Регистрация"
    )

    if register:
        panel = st.container()
    else:
        hero, panel = st.columns([1.2, 1], gap="large", vertical_alignment="center")
        hero.html(ASSETS / "hero.html")
    with panel.form("auth"):
        if register:
            st.html(
                '<div class="mm-tag">Новая анкета</div>'
                '<div class="mm-title">Что тебе нравится?</div>'
            )
            st.caption("Логин увидят другие участники. От 3 символов: A–Z, a–z, 0–9 и _.")
            left, right = st.columns(2)
        else:
            st.html(
                '<div class="mm-tag">Личный кабинет</div>'
                '<div class="mm-title">С возвращением!</div>'
            )
            st.caption("Войди, чтобы посмотреть, кто разделяет твои интересы.")
            left = right = st.container()
        name = left.text_input("Логин", max_chars=32, placeholder="Например, alex_25")
        password = right.text_input(
            "Пароль", type="password", max_chars=128, placeholder="От 8 символов"
        )
        if register:
            profile = profile_fields({})
        submit = st.form_submit_button(
            "Создать аккаунт" if register else "Войти", type="primary", width="stretch"
        )
    if submit:
        credentials = {"username": name.strip(), "password": password}
        with st.spinner(
            "Создаём анкету и ищем людей со схожими интересами…" if register else "Входим…"
        ):
            if register:
                session = api("POST", "/auth/signup", {**credentials, "profile": profile})
                state.token = session["token"]["access_token"]
                state.first_dashboard = (session["account"], session["recommendations"])
            else:
                state.token = api("POST", "/auth/login", credentials)["access_token"]
        st.rerun()


def ratings(prefix: str, defaults: dict[str, int]) -> dict[str, int]:
    cols = st.columns(2)
    return {
        k: cols[i % 2].slider(title, 0, 10, defaults.get(k, 5), key=f"{prefix}_{k}")
        for i, (k, title) in enumerate(SCORES.items())
    }


def show_prediction(body: object) -> None:
    result = api("POST", "/forward", body)
    st.success(f"Прогноз сохранён в истории · вероятность мэтча {result['probability']:.1%}")
    st.caption("Учебная оценка по данным Speed Dating. Она описывает решение после встречи.")


def recommendations(me: dict[str, Any], people: list[dict[str, Any]] | None) -> None:
    st.title("Знакомства")
    st.caption("Порядок анкет зависит от сходства интересов. Прогноз появится после двух оценок.")
    if people is None:
        people = api("GET", "/recommendations?limit=100")
    if not people:
        st.info("Ты здесь первым! Когда появятся новые анкеты, нажми «Обновить».")
        return
    by_id = {p["partner_id"]: p for p in people}

    def label(uid: int) -> str:
        p = by_id[uid]
        return f"{p['username']}  ·  {p['similarity']:.0%} сходства"

    uid = st.selectbox("Кандидаты", list(by_id), format_func=label)
    person = by_id[uid]
    other = person["interests"]
    common = [k for k in INTERESTS if other[k] is not None and me["profile"].get(k) is not None]
    score = person["similarity"]
    prob = person["probability"]
    top = [INTERESTS[k] for k in common if min(me["profile"][k], other[k]) >= 7]
    with st.container(border=True, key="match"):
        st.html(
            f'<div class="mm-match"><div><div class="mm-tag">Сходство интересов</div>'
            f'<div class="mm-name">@{escape(person["username"])}</div>'
            f"<small>Сравнили {len(common)} из {len(INTERESTS)} интересов</small></div>"
            f'<div class="mm-ring" style="--score:{score:.2%}"><b>{score:.0%}</b></div></div>'
        )
        if top:
            st.markdown("**Вам обоим нравится**")
            st.html("".join(f'<span class="mm-chip">{escape(label)}</span>' for label in top))
        if prob is not None:
            st.metric("Вероятность встретиться снова", f"{prob:.1%}")
        with st.expander("Сравнить интересы"):
            st.html('<b style="color:#b33456">● Ты</b>　<b style="color:#705397">● Собеседник</b>')
            rows = []
            for k in common:
                mine, theirs = me["profile"][k], other[k]
                rows.append(
                    f'<div class="mm-bars">{INTERESTS[k]}<div>'
                    f'<i style="width:{mine * 10}%;background:#b33456"></i>'
                    f'<i style="width:{theirs * 10}%;background:#9272be"></i>'
                    f"</div><b>{mine} / {theirs}</b></div>"
                )
            st.html("".join(rows))
        if prob is not None and st.button("Сохранить прогноз", type="primary"):
            show_prediction({"partner_id": uid})
    if person["username"].startswith("demo_"):
        st.info("Демоанкета не ответит на оценку. Для примера с двумя оценками открой «Прогноз».")
    elif person["rated_by_me"] and prob is None:
        st.info("Оценка сохранена. Ждём встречную оценку.")
    with st.expander("Изменить оценку" if person["rated_by_me"] else "Оценить после встречи"):
        with st.form(f"rate{uid}"):
            st.caption("При сохранении заменяются все шесть оценок.")
            scores = ratings(f"rate{uid}", {})
            save = st.form_submit_button("Сохранить оценку")
        if save:
            api("PUT", f"/ratings/{uid}", scores)
            state.notice = "Оценка сохранена"
            st.rerun()


def demo() -> None:
    st.title("Прогноз для примера")
    st.write(
        "Две вымышленные анкеты из примера проекта. Измени оценки и посмотри, как меняется прогноз."
    )
    pair = json.loads(Path(__file__).with_name("examples").joinpath("pair.json").read_text())
    with st.expander("Показать анкеты"):
        st.json({"Первый участник": pair["me"], "Второй участник": pair["partner"]})
    with st.form("demo"):
        for key, title in [
            ("my_scores", "Первый оценивает второго"),
            ("partner_scores", "Второй оценивает первого"),
        ]:
            st.subheader(title)
            pair[key] = ratings(key, pair[key])
        submit = st.form_submit_button("Рассчитать и сохранить", type="primary")
    if submit:
        show_prediction(pair)


def history() -> None:
    st.title("История прогнозов")
    page = int(st.number_input("Страница", min_value=1, value=1))
    rows = api("GET", f"/history?limit=20&offset={(page - 1) * 20}")
    if not rows:
        st.info("На этой странице пока нет записей.")
        return
    st.dataframe(
        [
            {
                "Дата (UTC)": r["created_at"][:16].replace("T", " "),
                "Пара": f"Участник №{r['partner_id']}" if r["partner_id"] else "Пример",
                "Вероятность": f"{r['probability']:.1%}",
                "Модель": r["model_version"],
            }
            for r in rows
        ],
        hide_index=True,
    )
    confirm = st.checkbox("Подтверждаю удаление всех моих прогнозов на всех страницах")
    if confirm and st.button("Удалить историю"):
        api("DELETE", "/history")
        st.rerun()


def main() -> None:
    st.set_page_config(page_title="MutualMatch", page_icon="💗", layout="wide")
    st.html(ASSETS / "design.css")
    if "notice" in state:
        st.info(state.pop("notice"))
    if "token" not in state:
        auth()
        return
    initial = state.pop("first_dashboard", None)
    me, people = initial if initial is not None else (api("GET", "/me"), None)
    with st.sidebar:
        st.html(LOGO)
        st.caption(f"@{me['username']} · №{me['id']}")
        page = st.radio("Меню", ["Знакомства", "Моя анкета", "Прогноз", "История", "О сервисе"])
        if st.button("Обновить"):
            st.rerun()
        if st.button("Выйти"):
            logout()
    if page == "Знакомства":
        recommendations(me, people)
    elif page == "Моя анкета":
        with st.form("edit"):
            updated = profile_fields(me["profile"])
            save = st.form_submit_button("Сохранить анкету", type="primary")
        if save:
            api("PUT", "/me", updated)
            st.success("Анкета обновлена")
    elif page == "Прогноз":
        demo()
    elif page == "История":
        history()
    else:
        st.title("О сервисе")
        info = api("GET", "/info")
        st.write(info["description"], info["limitations"])
        st.caption(f"{info['model']} · {info['features']} признаков · {info['version']}")
        st.subheader("Статистика API")
        stats = api("GET", "/stats")
        for key, label in [("all_requests", "Все запросы"), ("forward", "Прогнозы")]:
            st.markdown(f"**{label}**")
            row = stats[key]
            a, b, c = st.columns(3)
            a.metric("Вызовы", row["calls"])
            b.metric("Ошибки", row["errors"])
            ms = row["p50_ms"]
            c.metric("Медиана", "—" if ms is None else f"{ms:.1f} мс")
        with st.expander("Все показатели"):
            st.json(stats)


main()
