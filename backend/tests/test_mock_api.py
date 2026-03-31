from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_login_response_matches_contract():
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "password123"},
    )
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert body["data"]["user"]["role"] == "admin"


def test_movies_response_matches_contract():
    response = client.get("/api/v1/movies?page=1&size=20")
    body = response.json()
    assert response.status_code == 200
    assert body["code"] == 200
    assert "total" in body["data"]
    assert "items" in body["data"]


def test_report_wordcloud_returns_array_data():
    response = client.get("/api/v1/reports/movies/1001/wordcloud")
    body = response.json()
    assert response.status_code == 200
    assert isinstance(body["data"], list)
    assert body["data"][0]["name"] == "震撼"
