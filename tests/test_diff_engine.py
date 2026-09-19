"""Unit tests for change detection and diff engine."""

import pytest
from pathlib import Path
from config import Config
from models import ChangeType, DateState, Showtime, Theatre, TheatreMode
from state_manager import StateManager


@pytest.fixture
def clean_state_manager(tmp_path):
    mgr = StateManager(filepath=tmp_path / "test_state.json")
    mgr.is_first_run = False  # By default, treat as already initialized unless tested
    return mgr


@pytest.fixture
def base_config():
    cfg = Config()
    cfg.theatre_mode = TheatreMode.ALL.value
    cfg.notify_flags.new_theatre = True
    cfg.notify_flags.new_show = True
    cfg.notify_flags.removed_show = True
    cfg.notify_flags.booking_open = True
    cfg.notify_flags.timing_change = True
    cfg.notify_flags.new_date = True
    return cfg


def make_show(session_id: str, time_str: str, theatre_name: str, theatre_code: str, date_code="2026-09-20"):
    return Showtime(
        session_id=session_id,
        show_time=time_str,
        date_code=date_code,
        theatre_name=theatre_name,
        theatre_code=theatre_code,
        avail_status="1"
    )


def test_first_cycle_baseline(tmp_path, base_config):
    """Test that the first run establishes baseline without spamming notifications."""
    mgr = StateManager(filepath=tmp_path / "test_state.json")
    assert mgr.is_first_run is True

    # Current has existing shows
    sh1 = make_show("s1", "10:00 AM", "AMB Cinemas", "AMBC")
    th = Theatre(theatre_code="AMBC", theatre_name="AMB Cinemas", shows={"s1": sh1})
    current_dates = {"2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th})}

    changes = mgr.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=base_config,
        movie_title="The Paradise"
    )

    assert len(changes) == 0  # No spam on first run
    assert mgr.is_first_run is False
    assert "2026-09-20" in mgr.dates


def test_new_theatre_detection(clean_state_manager, base_config):
    """Test 4.1: Detection when a new theatre is added."""
    # Previous: AMB, PVR, Prasads
    sh_amb = make_show("amb1", "10:00 AM", "AMB Cinemas", "AMBC")
    th_amb = Theatre(theatre_code="AMBC", theatre_name="AMB Cinemas", shows={"amb1": sh_amb})
    clean_state_manager.dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th_amb})
    }

    # Current: AMB + AAA Cinemas
    sh_aaa = make_show("aaa1", "11:00 AM", "AAA Cinemas", "AAAC")
    th_aaa = Theatre(theatre_code="AAAC", theatre_name="AAA Cinemas", shows={"aaa1": sh_aaa})
    current_dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th_amb, "AAAC": th_aaa})
    }

    changes = clean_state_manager.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=base_config,
        movie_title="The Paradise"
    )

    theatre_changes = [c for c in changes if c.change_type == ChangeType.NEW_THEATRE]
    assert len(theatre_changes) == 1
    assert theatre_changes[0].theatre_name == "AAA Cinemas"


def test_new_show_detection(clean_state_manager, base_config):
    """Test 4.2: Detection when a new show is added."""
    # Previous: 10:00 AM, 1:30 PM, 5:00 PM
    s1 = make_show("s1", "10:00 AM", "AMB Cinemas", "AMBC")
    s2 = make_show("s2", "01:30 PM", "AMB Cinemas", "AMBC")
    s3 = make_show("s3", "05:00 PM", "AMB Cinemas", "AMBC")
    th_prev = Theatre(theatre_code="AMBC", theatre_name="AMB Cinemas", shows={"s1": s1, "s2": s2, "s3": s3})
    clean_state_manager.dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th_prev})
    }

    # Current: added 8:30 PM
    s4 = make_show("s4", "08:30 PM", "AMB Cinemas", "AMBC")
    th_curr = Theatre(theatre_code="AMBC", theatre_name="AMB Cinemas", shows={"s1": s1, "s2": s2, "s3": s3, "s4": s4})
    current_dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th_curr})
    }

    changes = clean_state_manager.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=base_config,
        movie_title="The Paradise"
    )

    show_changes = [c for c in changes if c.change_type == ChangeType.NEW_SHOW]
    assert len(show_changes) == 1
    assert show_changes[0].show_time == "08:30 PM"
    assert show_changes[0].theatre_name == "AMB Cinemas"


def test_removed_show_detection(clean_state_manager, base_config):
    """Test 4.3: Detection when a show is removed."""
    s1 = make_show("s1", "10:00 AM", "AMB Cinemas", "AMBC")
    s2 = make_show("s2", "01:30 PM", "AMB Cinemas", "AMBC")
    s3 = make_show("s3", "05:00 PM", "AMB Cinemas", "AMBC")
    th_prev = Theatre(theatre_code="AMBC", theatre_name="AMB Cinemas", shows={"s1": s1, "s2": s2, "s3": s3})
    clean_state_manager.dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th_prev})
    }

    # Current: 1:30 PM is removed
    th_curr = Theatre(theatre_code="AMBC", theatre_name="AMB Cinemas", shows={"s1": s1, "s3": s3})
    current_dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th_curr})
    }

    changes = clean_state_manager.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=base_config,
        movie_title="The Paradise"
    )

    removed_changes = [c for c in changes if c.change_type == ChangeType.REMOVED_SHOW]
    assert len(removed_changes) == 1
    assert removed_changes[0].show_time == "01:30 PM"


def test_booking_open_detection(clean_state_manager, base_config):
    """Test 4.4: Detection when booking opens for the movie."""
    clean_state_manager.booking_open = False

    changes = clean_state_manager.detect_changes(
        current_dates={},
        current_booking_open=True,
        current_available_dates=[],
        config=base_config,
        movie_title="The Paradise"
    )

    open_changes = [c for c in changes if c.change_type == ChangeType.BOOKING_OPEN]
    assert len(open_changes) == 1
    assert "Tickets are now ON SALE" in open_changes[0].details


def test_new_date_detection(clean_state_manager, base_config):
    """Test 4.5: Detection when a new date becomes available."""
    base_config.monitored_dates = ["2026-09-20", "2026-09-21", "2026-09-22"]
    clean_state_manager.available_dates = ["20260920", "20260921"]
    clean_state_manager.dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True),
        "2026-09-21": DateState(date_code="2026-09-21", available=True),
        "2026-09-22": DateState(date_code="2026-09-22", available=False),
    }

    # 22 Sep now becomes available
    current_dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True),
        "2026-09-21": DateState(date_code="2026-09-21", available=True),
        "2026-09-22": DateState(date_code="2026-09-22", available=True),
    }

    changes = clean_state_manager.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920", "20260921", "20260922"],
        config=base_config,
        movie_title="The Paradise"
    )

    date_changes = [c for c in changes if c.change_type == ChangeType.NEW_DATE]
    assert len(date_changes) == 1
    assert date_changes[0].date_str == "2026-09-22"


def test_timing_change_detection(clean_state_manager, base_config):
    """Test 4.6: Detection when a show's timing changes."""
    s1_old = make_show("s1", "05:00 PM", "AMB Cinemas", "AMBC")
    th_prev = Theatre(theatre_code="AMBC", theatre_name="AMB Cinemas", shows={"s1": s1_old})
    clean_state_manager.dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th_prev})
    }

    # Same session ID shifted to 5:30 PM
    s1_new = make_show("s1", "05:30 PM", "AMB Cinemas", "AMBC")
    th_curr = Theatre(theatre_code="AMBC", theatre_name="AMB Cinemas", shows={"s1": s1_new})
    current_dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"AMBC": th_curr})
    }

    changes = clean_state_manager.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=base_config,
        movie_title="The Paradise"
    )

    timing_changes = [c for c in changes if c.change_type == ChangeType.TIMING_CHANGE]
    assert len(timing_changes) == 1
    assert "05:00 PM ➔ 05:30 PM" in timing_changes[0].show_time


def test_duplicate_notification_prevention(clean_state_manager, base_config):
    """Test Section 13: Deduplication prevents repeating the same notification."""
    # Pre-populate state so only the new show is a difference
    clean_state_manager.booking_open = True
    clean_state_manager.available_dates = ["20260920"]
    th_prev = Theatre(theatre_code="PRHN", theatre_name="Prasads", shows={})
    clean_state_manager.dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"PRHN": th_prev})
    }

    sh = make_show("s_new", "09:00 PM", "Prasads", "PRHN")
    th_curr = Theatre(theatre_code="PRHN", theatre_name="Prasads", shows={"s_new": sh})
    current_dates = {
        "2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"PRHN": th_curr})
    }

    # First cycle produces 1 new show change
    c1 = clean_state_manager.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=base_config,
        movie_title="The Paradise"
    )
    assert len(c1) == 1

    # Second cycle with identical data produces 0 changes
    c2 = clean_state_manager.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=base_config,
        movie_title="The Paradise"
    )
    assert len(c2) == 0
