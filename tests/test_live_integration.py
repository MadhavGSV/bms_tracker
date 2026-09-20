"""Live integration test against BookMyShow with anti-bot verification."""

import pytest
from bms_client import BookMyShowClient
from config import Config
from monitor import BookMyShowMonitor


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_bms_client_bypass():
    """Verify that BookMyShowClient loads real BookMyShow without Cloudflare blocking."""
    client = BookMyShowClient(city="hyderabad", city_code="HYD", headless=True)
    try:
        await client.initialize()
        html = await client.fetch_page_html("https://in.bookmyshow.com/explore/movies-hyderabad")
        assert "Just a moment..." not in html
        assert "Sorry, you have been blocked" not in html
        assert "BookMyShow" in html
    finally:
        await client.close()


@pytest.mark.live
@pytest.mark.asyncio
async def test_live_monitor_single_cycle(tmp_path):
    """Verify a live single check cycle using BookMyShowMonitor in dry-run mode."""
    cfg = Config()
    cfg.movie_title = "Resident Evil"
    cfg.movie_url = "https://in.bookmyshow.com/movies/hyderabad/resident-evil/ET00498183"
    cfg.city = "hyderabad"
    cfg.city_code = "HYD"
    cfg.monitored_dates = ["2026-09-20"]
    cfg.theatre_mode = "favourites"
    cfg.telegram_bot_token = None

    monitor = BookMyShowMonitor(cfg)
    monitor.state_manager.filepath = tmp_path / "test_live_state.json"

    try:
        await monitor.initialize()
        changes = await monitor.run_check_cycle()
        # First cycle establishes baseline
        assert monitor.state_manager.is_first_run is False
        assert "2026-09-20" in monitor.state_manager.dates
        assert len(monitor.state_manager.dates["2026-09-20"].theatres) > 0
    finally:
        await monitor.bms_client.close()

