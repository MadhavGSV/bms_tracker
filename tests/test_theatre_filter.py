"""Unit tests for theatre filtering modes."""

import pytest
from config import Config
from models import ChangeType, DateState, Showtime, Theatre, TheatreMode
from state_manager import StateManager


def make_show(session_id: str, time_str: str, theatre_name: str, theatre_code: str):
    return Showtime(
        session_id=session_id,
        show_time=time_str,
        date_code="2026-09-20",
        theatre_name=theatre_name,
        theatre_code=theatre_code,
        avail_status="1"
    )


def test_theatre_mode_favourites_only(tmp_path):
    """Test that Mode 2 (Favourites only) suppresses non-favourite theatre alerts."""
    mgr = StateManager(filepath=tmp_path / "test_state.json")
    mgr.is_first_run = False

    cfg = Config()
    cfg.theatre_mode = TheatreMode.FAVOURITES.value
    cfg.favourite_theatres = ["AMB Cinemas", "Prasads"]

    # 1 favourite theatre and 1 non-favourite theatre
    th_amb = Theatre(
        theatre_code="AMBC",
        theatre_name="AMB Cinemas: Gachibowli",
        shows={"s1": make_show("s1", "10:00 AM", "AMB Cinemas: Gachibowli", "AMBC")}
    )
    th_other = Theatre(
        theatre_code="OTHR",
        theatre_name="Some Random Cinema: Uppal",
        shows={"s2": make_show("s2", "11:00 AM", "Some Random Cinema: Uppal", "OTHR")}
    )

    current_dates = {
        "2026-09-20": DateState(
            date_code="2026-09-20",
            available=True,
            theatres={"AMBC": th_amb, "OTHR": th_other}
        )
    }

    changes = mgr.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=cfg,
        movie_title="The Paradise"
    )

    # Only AMB Cinemas should produce changes, not Some Random Cinema
    theatre_names = [c.theatre_name for c in changes]
    assert any("AMB Cinemas" in name for name in theatre_names)
    assert not any("Some Random Cinema" in name for name in theatre_names)


def test_theatre_mode_all(tmp_path):
    """Test that Mode 1 (All) allows any theatre alerts."""
    mgr = StateManager(filepath=tmp_path / "test_state.json")
    mgr.is_first_run = False

    cfg = Config()
    cfg.theatre_mode = TheatreMode.ALL.value

    th_other = Theatre(
        theatre_code="OTHR",
        theatre_name="Some Random Cinema: Uppal",
        shows={"s2": make_show("s2", "11:00 AM", "Some Random Cinema: Uppal", "OTHR")}
    )

    current_dates = {
        "2026-09-20": DateState(
            date_code="2026-09-20",
            available=True,
            theatres={"OTHR": th_other}
        )
    }

    changes = mgr.detect_changes(
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=cfg,
        movie_title="The Paradise"
    )

    theatre_names = [c.theatre_name for c in changes]
    assert any("Some Random Cinema" in name for name in theatre_names)


def test_theatre_aliases_allu_and_mahesh():
    """Verify that alias names like 'Allu Cinemas' match 'AAA Cinemas: Ameerpet'."""
    mgr = StateManager()

    # User configured favourite as "Allu Cinemas" or "Allu"
    assert mgr.is_theatre_favourite("AAA Cinemas: Ameerpet", ["Allu Cinemas"]) is True
    assert mgr.is_theatre_favourite("AAA Cinemas: Ameerpet", ["Allu Arjun"]) is True
    assert mgr.is_theatre_favourite("AAA Cinemas: Ameerpet", ["AAA"]) is True

    # User configured favourite as "Mahesh Babu"
    assert mgr.is_theatre_favourite("AMB Cinemas: Gachibowli", ["Mahesh Babu"]) is True
    assert mgr.is_theatre_favourite("AMB Cinemas: Gachibowli", ["AMB"]) is True

    # User configured "Big Screen" / "PCX"
    assert mgr.is_theatre_favourite("Prasads Multiplex: Hyderabad", ["Big Screen"]) is True
    assert mgr.is_theatre_favourite("Prasads Multiplex: Hyderabad", ["PCX"]) is True

    # Non-match
    assert mgr.is_theatre_favourite("Random Cinema: Uppal", ["Allu Cinemas", "AMB"]) is False


def test_theatre_nexus_and_kokapet():
    """Verify that Nexus and Kokapet match accurately while Ameerpet does not match Kokapet."""
    mgr = StateManager()

    # PVR Nexus
    assert mgr.is_theatre_favourite("PVR: Nexus Mall, Kukatpally", ["PVR Nexus"]) is True
    assert mgr.is_theatre_favourite("PVR Nexus Hyderabad", ["PVR: Nexus Mall, Kukatpally"]) is True

    # Kokapet
    assert mgr.is_theatre_favourite("Allu Cinemas: Kokapet", ["Allu Cinemas: Kokapet"]) is True
    assert mgr.is_theatre_favourite("AAA Cinemas: Kokapet, Hyderabad", ["Allu Cinemas Kokapet"]) is True
    assert mgr.is_theatre_favourite("Asian Allu Cinemas: Kokapet", ["Allu Cinemas: Kokapet"]) is True

    # Ameerpet should NOT match when looking specifically for Kokapet
    assert mgr.is_theatre_favourite("AAA Cinemas: Ameerpet", ["Allu Cinemas: Kokapet"]) is False


