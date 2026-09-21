"""Unit tests for FastAPI Web Server endpoints."""

import pytest
from fastapi.testclient import TestClient
from config import Config
from monitor import BookMyShowMonitor
from web_server import create_app


@pytest.fixture
def client():
    import shutil
    from pathlib import Path
    cfg_path = Path("config.json")
    backup_path = Path("config.json.bak")
    if cfg_path.exists():
        shutil.copyfile(cfg_path, backup_path)

    cfg = Config()
    cfg.movie_title = "Resident Evil"
    cfg.format_filters = ["Dolby Atmos"]
    monitor = BookMyShowMonitor(cfg)
    app = create_app(monitor)
    test_client = TestClient(app)
    try:
        yield test_client
    finally:
        if backup_path.exists():
            shutil.move(backup_path, cfg_path)


def test_dashboard_html_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "BookMyShow" in response.text
    assert "Movie Alert Hub" in response.text


def test_api_status(client):
    response = client.get("/api/status")
    assert response.status_code == 200
    data = response.json()
    assert data["movie_title"] == "Resident Evil"
    assert data["city"] == "Hyderabad"
    assert "config" in data


def test_api_config_update(client):
    payload = {
        "movie_title": "Avengers Endgame",
        "theatre_mode": "favourites",
        "format_filters": ["IMAX", "PCX"],
        "check_interval_seconds": 180
    }
    response = client.post("/api/config", json=payload)
    assert response.status_code == 200
    data = response.json()
    assert data["success"] is True
    assert data["config"]["movie_title"] == "Avengers Endgame"
    assert data["config"]["format_filters"] == ["IMAX", "PCX"]
    assert data["config"]["check_interval_seconds"] == 180


def test_api_toggle_monitor(client):
    # Initially False or True
    res1 = client.post("/api/toggle-monitor")
    assert res1.status_code == 200
    initial_val = res1.json()["is_running"]

    res2 = client.post("/api/toggle-monitor")
    assert res2.status_code == 200
    assert res2.json()["is_running"] != initial_val


def test_health_endpoint(client):
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["healthy"] is True
    assert data["movie"] == "Resident Evil"


def test_api_cities_and_city_update(client):
    # 1. Fetch cities
    res = client.get("/api/cities")
    assert res.status_code == 200
    cities = res.json()["cities"]
    assert "bengaluru" in cities
    assert "mumbai" in cities
    assert "chennai" in cities

    # 2. Switch city to Bengaluru
    res_update = client.post("/api/config", json={"city": "bengaluru"})
    assert res_update.status_code == 200
    data = res_update.json()
    assert data["config"]["city"] == "bengaluru"
    assert data["config"]["city_code"] == "BANG"
    assert any("Urvashi" in t or "Vega City" in t for t in data["config"]["favourite_theatres"])

    # 3. Test city-specific theatres and formats
    res_theatres = client.get("/api/theatres/formats?city=bengaluru")
    assert res_theatres.status_code == 200
    t_data = res_theatres.json()
    assert t_data["city"] == "bengaluru"
    assert any("Urvashi" in t for t in t_data["theatres"].keys())
    assert "4K Dual RGB Laser" in t_data["formats"] or "IMAX" in t_data["formats"]

    # 4. Test Mumbai theatres and formats
    res_mumbai = client.get("/api/theatres/formats?city=mumbai")
    assert res_mumbai.status_code == 200
    m_data = res_mumbai.json()
    assert m_data["city"] == "mumbai"
    assert any("Palladium" in t for t in m_data["theatres"].keys())
    assert "ScreenX" in m_data["formats"] or "ICE Immersive" in m_data["formats"]


def test_api_movies_by_city(client):
    res_hyd = client.get("/api/movies?city=hyderabad")
    assert res_hyd.status_code == 200
    movies_hyd = res_hyd.json()
    assert isinstance(movies_hyd, list)

    res_bang = client.get("/api/movies?city=bengaluru")
    assert res_bang.status_code == 200
    movies_bang = res_bang.json()
    assert isinstance(movies_bang, list)
    if movies_bang:
        assert any("/movies/bengaluru/" in m.get("url", "") for m in movies_bang)
