"""State persistence and change detection diff engine."""

from __future__ import annotations
import json
import logging
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from config import Config
from models import Change, ChangeType, DateState, Showtime, Theatre, TheatreMode

logger = logging.getLogger("bms_monitor.state")

STATE_FILE_PATH = Path("state.json")


class StateManager:
    """Manages monitor state persistence and change detection."""

    def __init__(self, filepath: Path = STATE_FILE_PATH):
        self.filepath = filepath
        self.movie_title: str = ""
        self.movie_slug: str = ""
        self.event_id: Optional[str] = None
        self.booking_open: bool = False
        self.dates: Dict[str, DateState] = {}  # date_code -> DateState
        self.available_dates: List[str] = []
        self.notified_fingerprints: Set[str] = set()
        self.last_checked: Optional[str] = None
        self.is_first_run: bool = True

    def load(self):
        """Loads state from JSON file if it exists."""
        if not self.filepath.exists():
            self.is_first_run = True
            return

        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            self.movie_title = data.get("movie_title", "")
            self.movie_slug = data.get("movie_slug", "")
            self.event_id = data.get("event_id")
            self.booking_open = data.get("booking_open", False)
            self.available_dates = data.get("available_dates", [])
            self.notified_fingerprints = set(data.get("notified_fingerprints", []))
            self.last_checked = data.get("last_checked")

            self.dates = {}
            for d_code, d_data in data.get("dates", {}).items():
                self.dates[d_code] = DateState.from_dict(d_data)

            self.is_first_run = False
            logger.info(f"Loaded previous state with {len(self.dates)} dates and {len(self.notified_fingerprints)} notified fingerprints.")
        except Exception as e:
            logger.warning(f"Could not load state from {self.filepath}: {e}")
            self.is_first_run = True

    def save(self):
        """Saves current state to JSON file."""
        try:
            data = {
                "movie_title": self.movie_title,
                "movie_slug": self.movie_slug,
                "event_id": self.event_id,
                "booking_open": self.booking_open,
                "available_dates": self.available_dates,
                "notified_fingerprints": list(self.notified_fingerprints),
                "last_checked": self.last_checked,
                "dates": {k: v.to_dict() for k, v in self.dates.items()}
            }
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            logger.debug(f"Saved state to {self.filepath}")
        except Exception as e:
            logger.error(f"Failed to save state to {self.filepath}: {e}")

    def is_theatre_favourite(self, theatre_name: str, favourite_theatres: List[str]) -> bool:
        """Matches theatre name against favourite theatres list (case-insensitive substring, alphanumeric normalization and alias match)."""
        import re
        norm_theatre = re.sub(r"[^a-z0-9]", " ", theatre_name.lower())
        theatre_tokens = set(norm_theatre.split())

        for fav in favourite_theatres:
            norm_fav = re.sub(r"[^a-z0-9]", " ", fav.lower())
            fav_tokens = set(norm_fav.split())

            # 1. Exact normalized substring match
            if norm_fav.strip() and (norm_fav.strip() in norm_theatre or norm_theatre.strip() in norm_fav):
                return True

            # 2. Meaningful tokens subset match
            meaningful_fav_tokens = {
                t for t in fav_tokens
                if t not in {"cinema", "cinemas", "multiplex", "mall", "theatre", "theatres", "hyderabad"}
            }
            if meaningful_fav_tokens and meaningful_fav_tokens.issubset(theatre_tokens):
                return True

            # 3. Aliases & landmark match
            # PVR Atrium
            if "atrium" in fav_tokens and "atrium" in theatre_tokens:
                return True
            # PVR Inorbit
            if "inorbit" in fav_tokens and "inorbit" in theatre_tokens:
                return True
            # PVR Nexus / Nexus Mall
            if "nexus" in fav_tokens and "nexus" in theatre_tokens:
                return True
            # Allu Cinemas Kokapet / AAA Cinemas Kokapet
            if "kokapet" in fav_tokens:
                if "kokapet" in theatre_tokens and any(a in theatre_tokens for a in ["allu", "aaa", "asian", "cinemas"]):
                    return True
                continue
            # AAA Cinemas / Allu Arjun Cinemas (non-Kokapet)
            if "kokapet" not in theatre_tokens and any(a in fav_tokens for a in ["allu", "aaa"]) and any(a in theatre_tokens for a in ["allu", "aaa"]):
                return True
            # AMB Cinemas (Mahesh Babu)
            if any(a in fav_tokens for a in ["amb", "mahesh"]) and any(a in theatre_tokens for a in ["amb", "mahesh"]):
                return True
            # Prasads Multiplex / PCX / Big Screen
            if (any(a in fav_tokens for a in ["prasads", "pcx", "big"]) or "big screen" in norm_fav) and any(a in theatre_tokens for a in ["prasads", "pcx"]):
                return True
            # Urvashi (Bangalore)
            if "urvashi" in fav_tokens and "urvashi" in theatre_tokens:
                return True
            # Sathyam & Palazzo (Chennai)
            if any(a in fav_tokens for a in ["sathyam", "palazzo"]) and any(a in theatre_tokens for a in ["sathyam", "palazzo"]):
                return True
            # Palladium & Jio World (Mumbai)
            if any(a in fav_tokens for a in ["palladium", "jio"]) and any(a in theatre_tokens for a in ["palladium", "jio"]):
                return True
            # Priya & Select Citywalk (Delhi-NCR)
            if any(a in fav_tokens for a in ["priya", "citywalk"]) and any(a in theatre_tokens for a in ["priya", "citywalk"]):
                return True
        return False

    def detect_changes(
        self,
        current_dates: Dict[str, DateState],
        current_booking_open: bool,
        current_available_dates: List[str],
        config: Config,
        movie_title: str
    ) -> List[Change]:
        """
        Compares current state against previous state and returns list of new, filtered changes.
        """
        changes: List[Change] = []

        if self.is_first_run:
            logger.info("First monitoring cycle: establishing baseline state (suppressing flood notifications).")
            # Update internal state without generating changes
            self.dates = current_dates
            self.booking_open = current_booking_open
            self.available_dates = current_available_dates
            self.movie_title = movie_title
            self.is_first_run = False
            self.save()
            return []

        # 1. Movie Booking Open Detection
        if config.notify_flags.booking_open and not self.booking_open and current_booking_open:
            changes.append(Change(
                change_type=ChangeType.BOOKING_OPEN,
                movie_title=movie_title,
                date_str="All Dates",
                theatre_name="All Theatres",
                details=f"Tickets are now ON SALE for '{movie_title}' in {config.city.title()}!"
            ))

        # 2. Date Availability Changes (e.g. 22 Sep became available)
        if config.notify_flags.new_date:
            for d in config.monitored_dates:
                clean_d = d.replace("-", "")
                was_avail = self.dates.get(d, DateState(date_code=d, available=False)).available
                is_avail = current_dates.get(d, DateState(date_code=d, available=False)).available

                # Newly available or newly appeared in carousel
                became_available = is_avail and not was_avail
                newly_in_carousel = (
                    bool(self.available_dates) and
                    clean_d in current_available_dates and
                    clean_d not in self.available_dates
                )

                if became_available or newly_in_carousel:
                    changes.append(Change(
                        change_type=ChangeType.NEW_DATE,
                        movie_title=movie_title,
                        date_str=d,
                        theatre_name="Multiple Theatres",
                        details=f"Shows have become available for {d}!"
                    ))

        # 3. Per-Date and Per-Theatre Changes
        for date_str, cur_date_state in current_dates.items():
            prev_date_state = self.dates.get(date_str, DateState(date_code=date_str, available=False))

            # Check theatres
            format_filters = getattr(config, "format_filters", [])
            for t_code, cur_theatre in cur_date_state.theatres.items():
                is_fav = self.is_theatre_favourite(cur_theatre.theatre_name, config.favourite_theatres)

                # Filter according to mode
                if config.theatre_mode == TheatreMode.FAVOURITES.value and not is_fav:
                    continue

                # If format filters are specified, filter shows first
                matching_shows = [
                    s for s in cur_theatre.shows.values()
                    if s.matches_formats(format_filters)
                ]
                if format_filters and not matching_shows:
                    continue

                fav_prefix = "⭐ [FAVOURITE] " if is_fav else ""

                if t_code not in prev_date_state.theatres:
                    if config.notify_flags.new_theatre:
                        show_count = len(matching_shows) if format_filters else len(cur_theatre.shows)
                        fmt_info = f" matching {', '.join(format_filters)}" if format_filters else ""
                        changes.append(Change(
                            change_type=ChangeType.NEW_THEATRE,
                            movie_title=movie_title,
                            date_str=date_str,
                            theatre_name=cur_theatre.theatre_name,
                            details=f"{fav_prefix}New theatre added with {show_count} show(s){fmt_info}"
                        ))

                prev_theatre = prev_date_state.theatres.get(t_code, Theatre(theatre_code=t_code, theatre_name=cur_theatre.theatre_name))

                # Check show changes (New shows, Timing changes)
                for s_id, cur_show in cur_theatre.shows.items():
                    # Check format filter
                    if format_filters and not cur_show.matches_formats(format_filters):
                        continue

                    if s_id in prev_theatre.shows:
                        # Existing session: check for timing change
                        prev_show = prev_theatre.shows[s_id]
                        if prev_show.show_time != cur_show.show_time:
                            if config.notify_flags.timing_change:
                                changes.append(Change(
                                    change_type=ChangeType.TIMING_CHANGE,
                                    movie_title=movie_title,
                                    date_str=date_str,
                                    theatre_name=cur_theatre.theatre_name,
                                    show_time=f"{prev_show.show_time} ➔ {cur_show.show_time}",
                                    details=f"{fav_prefix}Show timing changed from {prev_show.show_time} to {cur_show.show_time}",
                                    booking_link=cur_show.booking_link
                                ))
                    else:
                        # New show added
                        if config.notify_flags.new_show:
                            attr_desc = f" ({cur_show.attributes})" if cur_show.attributes else ""
                            changes.append(Change(
                                change_type=ChangeType.NEW_SHOW,
                                movie_title=movie_title,
                                date_str=date_str,
                                theatre_name=cur_theatre.theatre_name,
                                show_time=cur_show.show_time,
                                details=f"{fav_prefix}New show added{attr_desc}",
                                booking_link=cur_show.booking_link
                            ))

                # Removed Shows
                if config.notify_flags.removed_show:
                    for prev_s_id, prev_show in prev_theatre.shows.items():
                        if format_filters and not prev_show.matches_formats(format_filters):
                            continue
                        if prev_s_id not in cur_theatre.shows:
                            changes.append(Change(
                                change_type=ChangeType.REMOVED_SHOW,
                                movie_title=movie_title,
                                date_str=date_str,
                                theatre_name=cur_theatre.theatre_name,
                                show_time=prev_show.show_time,
                                details=f"{fav_prefix}Show removed: {prev_show.show_time}"
                            ))

        # Deduplicate against previously notified changes
        unique_changes: List[Change] = []
        for ch in changes:
            fp = ch.generate_fingerprint()
            if fp not in self.notified_fingerprints:
                unique_changes.append(ch)
                self.notified_fingerprints.add(fp)

        # Update and persist state
        self.dates = current_dates
        self.booking_open = current_booking_open
        self.available_dates = current_available_dates
        self.movie_title = movie_title
        self.save()

        return unique_changes
