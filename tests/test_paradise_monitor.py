"""Unit tests for the dedicated Paradise movie monitor and robust theatre matching."""

import pytest
from pathlib import Path
from config import Config
from models import ChangeType, DateState, Showtime, Theatre
from state_manager import StateManager
from paradise_monitor import TARGET_THEATRES, TARGET_DATES, TARGET_MOVIE


def test_paradise_theatre_matching_all_five_cinemas():
    """Verifies that all 5 target theatres match regardless of punctuation, case, or aliases."""
    sm = StateManager(filepath=Path("test_dummy_state.json"))

    # Test cases: (input theatre from BookMyShow, expected match against TARGET_THEATRES)
    test_cases = [
        ("PVR: Atrium Gachibowli, Hyderabad", True),
        ("pvr atrium", True),
        ("PVR Atrium Mall", True),
        ("AAA Cinemas: Ameerpet", True),
        ("Allu Cinemas Ameerpet", True),
        ("Allu Arjun Cinemas", True),
        ("AMB Cinemas: Gachibowli", True),
        ("AMB Cinemas Hyderabad", True),
        ("PVR: Inorbit Mall, Cyberabad", True),
        ("PVR Superplex Inorbit: LUXE, PXL, 4DX: Cyberabad", True),
        ("pvr inorbit", True),
        ("Prasads Multiplex: Hyderabad", True),
        ("Prasads PCX Screen", True),
        ("prasads", True),
        # Negative test cases (should NOT match)
        ("Miraj Cinemas: Shalini Shivani", False),
        ("Cinepolis: DSL Virtue Mall, Uppal", False),
        ("Asian Cinemart: RC Puram", False),
    ]

    for theatre_name, should_match in test_cases:
        matched = sm.is_theatre_favourite(theatre_name, TARGET_THEATRES)
        assert matched == should_match, f"Failed for '{theatre_name}': expected {should_match}, got {matched}"


def test_paradise_dates_target_sep_23_and_24():
    """Verifies that the target dates are precisely 23 and 24 September 2026."""
    assert TARGET_DATES == ["2026-09-23", "2026-09-24"]


def test_all_shows_accepted_when_format_filters_empty():
    """Verifies that without format filters, ALL shows (2D, 3D, PCX, Dolby Atmos, 4DX) are accepted."""
    sm = StateManager(filepath=Path("test_dummy_state.json"))
    sm.is_first_run = False

    cfg = Config(
        movie_title=TARGET_MOVIE,
        monitored_dates=TARGET_DATES,
        theatre_mode="favourites",
        favourite_theatres=TARGET_THEATRES,
        format_filters=[]  # Empty list = ALL SHOWS
    )

    theatre = Theatre(
        theatre_code="AMB01",
        theatre_name="AMB Cinemas: Gachibowli",
        shows={
            "s1": Showtime(session_id="s1", show_time="10:00 AM", date_code="20260923", theatre_name="AMB Cinemas", theatre_code="AMB01", avail_status="1", attributes="2D"),
            "s2": Showtime(session_id="s2", show_time="01:30 PM", date_code="20260923", theatre_name="AMB Cinemas", theatre_code="AMB01", avail_status="1", attributes="DOLBY ATMOS"),
            "s3": Showtime(session_id="s3", show_time="06:00 PM", date_code="20260923", theatre_name="AMB Cinemas", theatre_code="AMB01", avail_status="1", attributes="PCX SCREEN"),
            "s4": Showtime(session_id="s4", show_time="09:45 PM", date_code="20260923", theatre_name="AMB Cinemas", theatre_code="AMB01", avail_status="1", attributes="4DX 3D"),
        }
    )

    cur_dates = {
        "2026-09-23": DateState(date_code="2026-09-23", available=True, theatres={"AMB01": theatre})
    }

    changes = sm.detect_changes(
        current_dates=cur_dates,
        current_booking_open=False,
        current_available_dates=["20260923"],
        config=cfg,
        movie_title=TARGET_MOVIE
    )

    new_shows = [c for c in changes if c.change_type == ChangeType.NEW_SHOW]
    # All 4 shows must be detected as new shows without any format filter drops!
    assert len(new_shows) == 4
    times = {s.show_time for s in new_shows}
    assert times == {"10:00 AM", "01:30 PM", "06:00 PM", "09:45 PM"}


def test_booking_open_detection_and_links():
    """Verifies that ticket booking open state triggers an alert with booking link."""
    sm = StateManager(filepath=Path("test_dummy_state.json"))
    sm.is_first_run = False
    sm.booking_open = False

    cfg = Config(
        movie_title=TARGET_MOVIE,
        monitored_dates=TARGET_DATES,
        theatre_mode="favourites",
        favourite_theatres=TARGET_THEATRES,
        format_filters=[]
    )

    changes = sm.detect_changes(
        current_dates={},
        current_booking_open=True,
        current_available_dates=["20260923", "20260924"],
        config=cfg,
        movie_title=TARGET_MOVIE
    )

    booking_changes = [c for c in changes if c.change_type == ChangeType.BOOKING_OPEN]
    assert len(booking_changes) == 1
    assert "Tickets are now ON SALE" in booking_changes[0].details


def test_random_interval_between_three_and_seven_minutes():
    """Verifies that the random interval is bounded between 180s (3m) and 420s (7m)."""
    from paradise_monitor import DEFAULT_MIN_INTERVAL_SECONDS, DEFAULT_MAX_INTERVAL_SECONDS, ParadiseMonitor
    import random

    assert DEFAULT_MIN_INTERVAL_SECONDS == 180
    assert DEFAULT_MAX_INTERVAL_SECONDS == 420

    pm = ParadiseMonitor()
    assert pm.min_interval == 180
    assert pm.max_interval == 420

    # Test 50 iterations of random sleep values
    for _ in range(50):
        sleep_val = random.randint(pm.min_interval, pm.max_interval)
        assert 180 <= sleep_val <= 420

