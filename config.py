"""Configuration management for BookMyShow Monitor."""

from __future__ import annotations
import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import List, Dict, Optional
from dotenv import load_dotenv

from models import TheatreMode

load_dotenv()

CONFIG_FILE_PATH = Path("config.json")


@dataclass
class NotifyFlags:
    new_theatre: bool = True
    new_show: bool = True
    removed_show: bool = False
    booking_open: bool = True
    timing_change: bool = True
    new_date: bool = True

    def to_dict(self) -> Dict[str, bool]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, bool]) -> NotifyFlags:
        return cls(
            new_theatre=data.get("new_theatre", True),
            new_show=data.get("new_show", True),
            removed_show=data.get("removed_show", False),
            booking_open=data.get("booking_open", True),
            timing_change=data.get("timing_change", True),
            new_date=data.get("new_date", True),
        )


SUPPORTED_CITIES = {
    "hyderabad": {"code": "HYD", "name": "Hyderabad", "slug": "hyderabad"},
    "bengaluru": {"code": "BANG", "name": "Bengaluru", "slug": "bengaluru"},
    "bangalore": {"code": "BANG", "name": "Bengaluru", "slug": "bengaluru"},
    "mumbai": {"code": "MUM", "name": "Mumbai", "slug": "mumbai"},
    "delhi": {"code": "NCR", "name": "Delhi-NCR", "slug": "national-capital-region-ncr"},
    "delhi-ncr": {"code": "NCR", "name": "Delhi-NCR", "slug": "national-capital-region-ncr"},
    "ncr": {"code": "NCR", "name": "Delhi-NCR", "slug": "national-capital-region-ncr"},
    "chennai": {"code": "CHEN", "name": "Chennai", "slug": "chennai"},
    "pune": {"code": "PUNE", "name": "Pune", "slug": "pune"},
    "kochi": {"code": "KOCH", "name": "Kochi", "slug": "kochi"},
    "kolkata": {"code": "KOLK", "name": "Kolkata", "slug": "kolkata"},
    "ahmedabad": {"code": "AHD", "name": "Ahmedabad", "slug": "ahmedabad"},
    "chandigarh": {"code": "CHD", "name": "Chandigarh", "slug": "chandigarh"}
}

CITY_DEFAULT_FAVOURITES = {
    "hyderabad": ["AMB Cinemas", "Prasads Multiplex", "AAA Cinemas: Ameerpet", "PVR: Nexus Mall, Kukatpally", "INOX GVK One"],
    "bengaluru": ["Urvashi Cinema", "PVR: Vega City, Bannerghatta Road", "PVR: Orion Mall, Rajajinagar", "PVR: Forum Mall, Koramangala"],
    "mumbai": ["PVR: Phoenix Palladium, Lower Parel", "Maison PVR: Jio World Drive", "PVR: INOX Megaplex, Inorbit Mall Malad", "Cinepolis: Viviana Mall, Thane"],
    "national-capital-region-ncr": ["PVR: Priya, Vasant Vihar", "PVR: Select Citywalk, Saket", "PVR: Logix City Center, Noida", "PVR: Director's Cut"],
    "chennai": ["SPI: Sathyam Cinemas, Royapettah", "SPI: Palazzo Cinemas, Nexus Vijaya Mall", "PVR: Grand Galada, Pallavaram", "Vettri Theatres: Chromepet"],
    "pune": ["Cinepolis: Seasons Mall, Magarpatta", "PVR: Phoenix Marketcity, Viman Nagar"],
    "kochi": ["PVR: Lulu Mall, Edapally", "Cinepolis: Centre Square Mall", "Shenoys Theatre: MG Road"]
}


@dataclass
class Config:
    movie_title: str = "The Paradise"
    movie_url: Optional[str] = None
    city: str = "hyderabad"
    city_code: str = "HYD"

    def set_city(self, city_name: str, update_favourites: bool = True) -> bool:
        """Sets the active city and corresponding BookMyShow region code."""
        key = city_name.strip().lower().replace(" ", "-")
        if key in SUPPORTED_CITIES:
            info = SUPPORTED_CITIES[key]
            self.city = info["slug"]
            self.city_code = info["code"]
            if update_favourites and self.city in CITY_DEFAULT_FAVOURITES:
                self.favourite_theatres = list(CITY_DEFAULT_FAVOURITES[self.city])
            return True
        # Custom city fallback
        self.city = key
        self.city_code = key[:3].upper()
        return True
    monitored_dates: List[str] = field(default_factory=lambda: [
        "2026-09-20",
        "2026-09-21",
        "2026-09-22",
        "2026-09-23",
    ])
    theatre_mode: str = TheatreMode.FAVOURITES.value  # "all" or "favourites"
    favourite_theatres: List[str] = field(default_factory=lambda: [
        "AMB Cinemas",
        "PVR Nexus Mall",
        "AAA Cinemas",
        "Prasads",
        "INOX GVK",
    ])
    format_filters: List[str] = field(default_factory=list)  # e.g. ["Dolby Atmos", "PCX", "IMAX", "2D"]
    auto_track_new_dates: bool = True  # Automatically monitor surprise newly opened dates on BMS
    check_interval_seconds: int = 300  # 5 minutes
    min_user_interval_minutes: int = 5  # Hard deck: regular users cannot set below this without admin approval
    notify_flags: NotifyFlags = field(default_factory=NotifyFlags)
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    admin_chat_id: Optional[str] = None  # Owner/Admin who can approve new users
    allowed_chat_ids: List[str] = field(default_factory=list)  # Approved user IDs
    pending_requests: Dict[str, str] = field(default_factory=dict)  # user_id -> username
    invite_tokens: Dict[str, str] = field(default_factory=dict)  # token -> role
    headless: bool = True

    def to_dict(self) -> Dict:
        res = asdict(self)
        res["notify_flags"] = self.notify_flags.to_dict()
        return res

    def save(self, filepath: Path = CONFIG_FILE_PATH):
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(self.to_dict(), f, indent=2)

    @classmethod
    def load(cls, filepath: Path = CONFIG_FILE_PATH) -> Config:
        cfg = cls()
        if filepath.exists():
            try:
                with open(filepath, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if "notify_flags" in data and isinstance(data["notify_flags"], dict):
                    data["notify_flags"] = NotifyFlags.from_dict(data["notify_flags"])
                # Update cfg fields
                for k, v in data.items():
                    if hasattr(cfg, k):
                        setattr(cfg, k, v)
            except Exception as e:
                print(f"[Warning] Failed to load {filepath}: {e}")

        # Environment variable overrides
        env_token = os.getenv("TELEGRAM_BOT_TOKEN")
        if env_token:
            cfg.telegram_bot_token = env_token

        env_chat_id = os.getenv("TELEGRAM_CHAT_ID")
        if env_chat_id:
            cfg.telegram_chat_id = env_chat_id

        env_admin_id = os.getenv("TELEGRAM_ADMIN_CHAT_ID")
        if env_admin_id:
            cfg.admin_chat_id = env_admin_id

        env_movie = os.getenv("MOVIE_TITLE")
        if env_movie:
            cfg.movie_title = env_movie

        env_movie_url = os.getenv("MOVIE_URL")
        if env_movie_url:
            cfg.movie_url = env_movie_url

        env_interval = os.getenv("CHECK_INTERVAL_SECONDS")
        if env_interval and env_interval.isdigit():
            cfg.check_interval_seconds = int(env_interval)

        return cfg

