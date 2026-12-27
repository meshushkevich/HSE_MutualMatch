import json
import secrets
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
import pytest
from app.config import settings
from fastapi.testclient import TestClient

pair = json.loads((Path(__file__).resolve().parents[1] / "examples/pair.json").read_text())


def signup(client: TestClient, profile: str = "me") -> tuple[int, dict[str, str]]:
    credentials = {"username": secrets.token_hex(5), "password": secrets.token_urlsafe(16)}
    body = {**credentials, "profile": pair[profile]}
    response = client.post("/auth/register", json=body)
    assert response.status_code == 201
    assert "password" not in response.text
    token = client.post("/auth/login", json=credentials).json()["access_token"]
    return response.json()["id"], {"Authorization": f"Bearer {token}"}


def test_public(client: TestClient) -> None:
    assert client.get("/info").json()["features"] == 14
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    assert schema["paths"]["/forward"]["post"]["security"]
    schemes = schema["components"]["securitySchemes"]
    assert schemes["MutualMatchJWT"]["name"] == "X-MutualMatch-Token"
    assert schemes["HTTPBearer"]["scheme"] == "bearer"
    assert {"MutualMatchJWT": []} in schema["paths"]["/me"]["get"]["security"]


def test_protected(client: TestClient) -> None:
    assert client.delete("/history").status_code == 401
    assert client.post("/forward", json=pair).status_code == 401
    assert client.get("/history", headers={"Authorization": "Bearer invalid"}).status_code == 401
    uid, _ = signup(client)
    expired = jwt.encode(
        {"sub": str(uid), "exp": datetime.now(UTC) - timedelta(minutes=1)},
        settings.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    assert client.get("/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401


def test_cloud_jwt(client: TestClient) -> None:
    uid, auth = signup(client)
    header = {"X-MutualMatch-Token": auth["Authorization"].removeprefix("Bearer ")}
    assert client.get("/me", headers=header).json()["id"] == uid
    assert client.get("/me", headers={"X-MutualMatch-Token": "invalid"}).status_code == 401
    assert client.get("/me", headers={**auth, **header}).status_code == 401


def test_validation(client: TestClient) -> None:
    uid, auth = signup(client)
    invalid = {**pair, "me": {**pair["me"], "tv": 11}}
    assert client.post("/forward", json=invalid, headers=auth).status_code == 422
    assert client.post("/forward", json={"partner_id": uid}, headers=auth).status_code == 400
    assert client.post("/forward", json={"partner_id": 99999}, headers=auth).status_code == 404
    assert client.get("/history", headers=auth).json() == []


def test_history(client: TestClient) -> None:
    _, a = signup(client)
    _, b = signup(client)
    result = client.post("/forward", json=pair, headers=a)
    assert result.status_code == 200
    assert result.json()["probability"] == pytest.approx(0.43692660132555383)
    assert client.get("/history", headers=a).json() == [result.json()]
    assert client.get("/history", headers=b).json() == []
    assert client.delete("/history", headers=b).json() == {"deleted": 0}
    assert client.delete("/history", headers=a).json() == {"deleted": 1}
    assert client.get("/history", headers=a).json() == []
    metrics = client.get("/stats").json()["forward"]
    assert metrics["calls"] >= 1
    assert 0 <= metrics["p50_ms"] <= metrics["p95_ms"] <= metrics["p99_ms"]


def test_recommendations(client: TestClient) -> None:
    first, a = signup(client)
    second, b = signup(client, "partner")
    candidates = client.get("/recommendations", headers=a).json()
    assert all(c["partner_id"] != first for c in candidates)
    assert all(c["probability"] is None for c in candidates)
    assert [c["similarity"] for c in candidates] == sorted(
        [c["similarity"] for c in candidates], reverse=True
    )
    assert client.put(f"/ratings/{second}", json=pair["my_scores"], headers=a).status_code == 200
    assert client.post("/forward", json={"partner_id": second}, headers=a).status_code == 400
    assert (
        client.put(f"/ratings/{first}", json=pair["partner_scores"], headers=b).status_code == 200
    )
    results = client.get("/recommendations?limit=100", headers=a).json()
    assert [r["similarity"] for r in results] == sorted(
        (r["similarity"] for r in results), reverse=True
    )
    item = next(r for r in results if r["partner_id"] == second)
    assert item["partner_id"] == second and item["basis"] == "model"
    assert "race" not in item["interests"]
    saved = client.post("/forward", json={"partner_id": second}, headers=a).json()
    assert saved["probability"] == item["probability"] == pytest.approx(0.43692660132555383)


def test_profile_and_login(client: TestClient) -> None:
    credentials = {"username": secrets.token_hex(6), "password": secrets.token_urlsafe(15)}
    profile = {"tv": 3, "movies": 8, "tvsports": 1}
    data = {**credentials, "profile": profile}
    assert client.post("/auth/register", json=data).status_code == 201
    assert client.post("/auth/register", json=data).status_code == 400
    wrong = {**credentials, "password": secrets.token_urlsafe(15)}
    assert client.post("/auth/login", json=wrong).status_code == 401
    token = client.post("/auth/login", json=credentials).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    profile["tv"] = 9
    assert client.put("/me", json=profile, headers=auth).status_code == 200
    assert client.get("/me", headers=auth).json()["profile"]["tv"] == 9
    minimal = {**pair, "me": profile, "partner": profile}
    result = client.post("/forward", json=minimal, headers=auth)
    assert 0 < result.json()["probability"] < 1


def test_all_interests(client: TestClient) -> None:
    from app.schemas import Interests

    from scripts.generate_splits import INTEREST_COLUMNS

    assert set(Interests.model_fields) == set(INTEREST_COLUMNS)
    _, auth = signup(client)
    original = client.post("/forward", json=pair, headers=auth).json()["probability"]
    for field in INTEREST_COLUMNS:
        changed = {**pair, "partner": {**pair["partner"], field: 0}}
        result = client.post("/forward", json=changed, headers=auth)
        assert result.status_code == 200
        if field in ("tv", "movies", "tvsports"):
            assert result.json()["probability"] != original, field
        else:
            assert result.json()["probability"] == original, field
    invalid = {**pair["me"], "yoga": 11}
    assert client.put("/me", json=invalid, headers=auth).status_code == 422


def test_similarity() -> None:
    from app.matching import similarity
    from app.schemas import Interests

    from scripts.generate_splits import INTEREST_COLUMNS

    full = Interests.model_validate(dict.fromkeys(INTEREST_COLUMNS, 5))
    old = Interests(tv=5, movies=5, tvsports=5)
    assert similarity(full, old) == (1, 3)
    for name in INTEREST_COLUMNS:
        changed = full.model_copy(update={name: 0})
        assert similarity(full, changed) == (round(1 - 5 / 170, 4), 17)


def test_signup_session(client: TestClient) -> None:
    signup(client)
    body = {
        "username": secrets.token_hex(6),
        "password": secrets.token_hex(16),
        "profile": pair["me"],
    }
    response = client.post("/auth/signup", json=body)
    assert response.status_code == 201
    data = response.json()
    assert "password" not in response.text
    headers = {"X-MutualMatch-Token": data["token"]["access_token"]}
    assert data["account"] == client.get("/me", headers=headers).json()
    assert (
        data["recommendations"] == client.get("/recommendations?limit=100", headers=headers).json()
    )
    assert client.post("/auth/signup", json=body).status_code == 400
