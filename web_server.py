"""FastAPI Web Server for BookMyShow Monitor Dashboard."""

from __future__ import annotations
import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional
from fastapi import FastAPI, BackgroundTasks, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel

from config import Config
from models import TheatreMode

logger = logging.getLogger("bms_monitor.web")

DASHBOARD_HTML_PATH = Path(__file__).parent / "templates" / "dashboard.html"


class ConfigUpdateRequest(BaseModel):
    movie_title: Optional[str] = None
    movie_url: Optional[str] = None
    city: Optional[str] = None
    theatre_mode: Optional[str] = None
    favourite_theatres: Optional[List[str]] = None
    format_filters: Optional[List[str]] = None
    monitored_dates: Optional[List[str]] = None
    check_interval_seconds: Optional[int] = None
    notify_flags: Optional[Dict[str, bool]] = None


def create_app(monitor=None) -> FastAPI:
    """Creates FastAPI app wired to the monitor instance."""
    app = FastAPI(title="BookMyShow Monitor Hub")

    # If monitor is not provided, create a standalone one
    if monitor is None:
        from monitor import BookMyShowMonitor
        cfg = Config.load()
        monitor = BookMyShowMonitor(cfg)

    app.state.monitor = monitor

    @app.get("/", response_class=HTMLResponse)
    async def get_dashboard():
        if DASHBOARD_HTML_PATH.exists():
            content = DASHBOARD_HTML_PATH.read_text(encoding="utf-8")
        else:
            content = "<h1>Dashboard template not found</h1>"
        return HTMLResponse(content=content)

    @app.get("/health")
    @app.get("/api/health")
    async def get_health():
        m = app.state.monitor
        return {
            "status": "ok",
            "healthy": True,
            "movie": m.config.movie_title,
            "monitoring": m.is_running,
            "last_checked": m.state_manager.last_checked or "Never"
        }

    @app.get("/api/status")
    async def get_status():
        m = app.state.monitor
        return {
            "is_running": m.is_running,
            "movie_title": m.config.movie_title,
            "city": m.config.city.title(),
            "booking_open": m.state_manager.booking_open,
            "last_checked": m.state_manager.last_checked or "Never",
            "available_dates": m.state_manager.available_dates,
            "config": m.config.to_dict()
        }

    @app.get("/api/movies")
    async def get_movies(city: Optional[str] = None):
        import re
        from config import SUPPORTED_CITIES
        m = app.state.monitor
        target_city = (city or m.config.city or "hyderabad").strip().lower()
        slug = SUPPORTED_CITIES.get(target_city, {}).get("slug", target_city)

        # 1. Check city-specific cache
        city_movies_path = Path(f"available_movies_{slug}.json")
        if city_movies_path.exists():
            try:
                with open(city_movies_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to read {city_movies_path}: {e}")

        # 2. Check base available_movies.json and adapt URLs for selected city
        movies_path = Path("available_movies.json")
        if movies_path.exists():
            try:
                with open(movies_path, "r", encoding="utf-8") as f:
                    base_movies = json.load(f)
                if slug == "hyderabad":
                    return base_movies
                adapted = []
                for mv in base_movies:
                    u = mv.get("url", "")
                    adapted_url = re.sub(r"/movies/[^/]+/", f"/movies/{slug}/", u) if u else ""
                    adapted.append({
                        "title": mv["title"],
                        "slug": mv["slug"],
                        "event_id": mv["event_id"],
                        "url": adapted_url,
                        "info": mv.get("info", "")
                    })
                return adapted
            except Exception as e:
                logger.warning(f"Failed to read available_movies.json: {e}")

        # Fallback to live fetch
        try:
            movies = await m.bms_client.fetch_available_movies()
            return movies
        except Exception as e:
            logger.error(f"Error fetching movies: {e}")
            return []

    @app.get("/api/shows")
    async def get_shows():
        shows_path = Path("current_shows.json")
        if shows_path.exists():
            try:
                with open(shows_path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                logger.warning(f"Failed to read current_shows.json: {e}")

        # Generate summary from state manager
        m = app.state.monitor
        m.export_shows_summary("current_shows.json")
        if shows_path.exists():
            with open(shows_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"dates": {}}

    @app.get("/api/cities")
    async def get_cities():
        from config import SUPPORTED_CITIES, CITY_DEFAULT_FAVOURITES
        return {
            "cities": SUPPORTED_CITIES,
            "default_favourites": CITY_DEFAULT_FAVOURITES
        }

    @app.get("/api/theatres/formats")
    async def get_theatre_formats(city: Optional[str] = None):
        from theatre_profiler import theatre_profiler
        from config import SUPPORTED_CITIES
        theatre_profiler.load()
        m = app.state.monitor
        target_city = (city or m.config.city or "hyderabad").strip().lower()
        slug = SUPPORTED_CITIES.get(target_city, {}).get("slug", target_city)
        city_name = SUPPORTED_CITIES.get(slug, {}).get("name", slug.title())
        theatres = theatre_profiler.get_theatres_for_city(slug)
        formats = theatre_profiler.get_formats_for_city(slug)
        return {
            "city": slug,
            "city_name": city_name,
            "theatres": theatres,
            "formats": formats
        }

    @app.post("/api/config")
    async def update_config(req: ConfigUpdateRequest):
        m = app.state.monitor
        cfg = m.config

        if req.city and req.city.strip().lower() != cfg.city.lower():
            cfg.set_city(req.city, update_favourites=(req.favourite_theatres is None))
            m.bms_client.city = cfg.city
            m.bms_client.city_code = cfg.city_code
            m.state_manager.is_first_run = True

        if req.movie_title and req.movie_title != cfg.movie_title:
            cfg.movie_title = req.movie_title.strip()
            cfg.movie_url = req.movie_url
            # Reset first run so new movie initializes baseline cleanly
            m.state_manager.is_first_run = True

        if req.theatre_mode in (TheatreMode.ALL.value, TheatreMode.FAVOURITES.value):
            cfg.theatre_mode = req.theatre_mode

        if req.favourite_theatres is not None:
            cfg.favourite_theatres = req.favourite_theatres

        if req.format_filters is not None:
            cfg.format_filters = req.format_filters

        if req.monitored_dates is not None:
            cfg.monitored_dates = req.monitored_dates

        if req.check_interval_seconds is not None and req.check_interval_seconds > 0:
            cfg.check_interval_seconds = req.check_interval_seconds

        if req.notify_flags is not None:
            for k, v in req.notify_flags.items():
                if hasattr(cfg.notify_flags, k):
                    setattr(cfg.notify_flags, k, bool(v))

        cfg.save()
        return {"success": True, "config": cfg.to_dict()}

    @app.post("/api/check-now")
    async def check_now(background_tasks: BackgroundTasks):
        m = app.state.monitor

        async def _run():
            try:
                await m.run_check_cycle()
            except Exception as e:
                logger.error(f"Manual check cycle failed: {e}")

        background_tasks.add_task(_run)
        return {"success": True, "message": "Check cycle initiated in background."}

    @app.post("/api/toggle-monitor")
    async def toggle_monitor():
        m = app.state.monitor
        m.is_running = not m.is_running
        return {"is_running": m.is_running}

    @app.post("/api/test-telegram")
    async def test_telegram():
        m = app.state.monitor
        try:
            delivered = await m.notifier.send_alert(
                "BookMyShow Alert Test",
                f"✅ Connected to BookMyShow Monitor for <b>{m.config.movie_title}</b> in <b>{m.config.city.title()}</b>!\n\nNotifications are functioning properly."
            )
            if delivered:
                return {"success": True, "message": "Notification sent successfully."}
            else:
                return {"success": False, "message": "Telegram not configured (printed to console/dry-run). Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID."}
        except Exception as e:
            return {"success": False, "message": str(e)}

    return app
