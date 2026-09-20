"""Data models for BookMyShow Movie Show Monitor."""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional, Dict, List, Any


class ChangeType(str, Enum):
    NEW_THEATRE = "NEW_THEATRE"
    NEW_SHOW = "NEW_SHOW"
    REMOVED_SHOW = "REMOVED_SHOW"
    BOOKING_OPEN = "BOOKING_OPEN"
    TIMING_CHANGE = "TIMING_CHANGE"
    NEW_DATE = "NEW_DATE"


class TheatreMode(str, Enum):
    ALL = "all"
    FAVOURITES = "favourites"


@dataclass
class Showtime:
    session_id: str
    show_time: str
    date_code: str  # YYYYMMDD
    theatre_name: str
    theatre_code: str
    avail_status: str  # e.g., "1" (Available), "2" (Fast filling), "3" (Almost full), etc.
    attributes: str = ""  # e.g., "PCX SCREEN", "2D", "ATMOS"
    booking_link: str = ""

    def matches_formats(self, format_filters: List[str]) -> bool:
        """
        Checks if showtime attributes match the given format filters.
        If format_filters is empty, returns True (no filtering).
        """
        if not format_filters:
            return True
        attr = (self.attributes or "").strip().lower()
        for f in format_filters:
            f_clean = f.strip().lower()
            if not f_clean:
                continue
            if f_clean == "all":
                return True
            # Direct substring match (e.g. 'pcx' in 'pcx screen', 'dolby' in 'dolby atmos')
            if f_clean in attr:
                return True
            # Special aliases
            if f_clean in ("dolby cinema 2d", "dolby cinema", "dolby 2d"):
                if ("dolby" in attr or "atmos" in attr) and ("2d" in attr or "3d" not in attr):
                    return True
                if "dolby cinema" in attr:
                    return True
            if f_clean in ("dolby", "dolby atmos", "atmos") and ("atmos" in attr or "dolby" in attr):
                return True
            if f_clean in ("p[xl]", "pxl", "pxl laser"):
                if "pxl" in attr or "p[xl]" in attr:
                    return True
            if f_clean in ("screenx", "screen-x", "screen x"):
                if "screenx" in attr or "screen-x" in attr or "screen x" in attr:
                    return True
            if f_clean in ("ice", "ice immersive"):
                if "ice" in attr:
                    return True
            if f_clean in ("epiq", "epiq screen"):
                if "epiq" in attr:
                    return True
            if f_clean in ("macro xe", "macroxe"):
                if "macro" in attr:
                    return True
            if f_clean in ("led", "led screen", "onyx"):
                if "led" in attr or "onyx" in attr:
                    return True
            if f_clean in ("laser", "barco laser", "rgb laser"):
                if "laser" in attr or "barco" in attr:
                    return True
            if f_clean in ("vip", "insignia", "luxe", "gold class", "vip / insignia"):
                if any(x in attr for x in ("vip", "insignia", "luxe", "gold")):
                    return True
            if f_clean in ("reald 3d", "reald"):
                if "reald" in attr:
                    return True
            if f_clean == "2d":
                # Matches explicit 2D or standard non-3D screening
                if "2d" in attr or ("3d" not in attr and "4dx" not in attr and "imax" not in attr):
                    return True
            if f_clean == "3d" and "3d" in attr:
                return True
        return False

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Showtime:
        return cls(**data)


@dataclass
class Theatre:
    theatre_code: str
    theatre_name: str
    shows: Dict[str, Showtime] = field(default_factory=dict)  # session_id -> Showtime

    def to_dict(self) -> Dict[str, Any]:
        return {
            "theatre_code": self.theatre_code,
            "theatre_name": self.theatre_name,
            "shows": {k: v.to_dict() for k, v in self.shows.items()}
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Theatre:
        shows = {
            k: Showtime.from_dict(v) for k, v in data.get("shows", {}).items()
        }
        return cls(
            theatre_code=data["theatre_code"],
            theatre_name=data["theatre_name"],
            shows=shows
        )


@dataclass
class DateState:
    date_code: str  # YYYYMMDD or YYYY-MM-DD
    available: bool = True
    theatres: Dict[str, Theatre] = field(default_factory=dict)  # theatre_code -> Theatre

    def to_dict(self) -> Dict[str, Any]:
        return {
            "date_code": self.date_code,
            "available": self.available,
            "theatres": {k: v.to_dict() for k, v in self.theatres.items()}
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DateState:
        theatres = {
            k: Theatre.from_dict(v) for k, v in data.get("theatres", {}).items()
        }
        return cls(
            date_code=data["date_code"],
            available=data.get("available", True),
            theatres=theatres
        )


@dataclass
class Change:
    change_type: ChangeType
    movie_title: str
    date_str: str
    theatre_name: str
    details: str
    show_time: Optional[str] = None
    booking_link: Optional[str] = None
    fingerprint: str = ""

    def generate_fingerprint(self) -> str:
        """Generate unique hashable string to prevent duplicate notifications."""
        return f"{self.change_type.value}:{self.movie_title}:{self.date_str}:{self.theatre_name}:{self.show_time or ''}:{self.details}"

    def __post_init__(self):
        if not self.fingerprint:
            self.fingerprint = self.generate_fingerprint()

