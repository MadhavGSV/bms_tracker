"""Tests for screen format filtering in Showtime and StateManager."""

import pytest
from config import Config
from models import Showtime, Theatre, DateState, ChangeType
from state_manager import StateManager


def test_showtime_format_matching():
    s_atmos = Showtime(
        session_id="1",
        show_time="10:00 AM",
        date_code="20260920",
        theatre_name="AMB Cinemas",
        theatre_code="AMBH",
        avail_status="1",
        attributes="BARCO FLAGSHIP LASER DOLBY ATMOS"
    )
    s_pcx = Showtime(
        session_id="2",
        show_time="01:00 PM",
        date_code="20260920",
        theatre_name="Prasads Multiplex",
        theatre_code="PRHN",
        avail_status="1",
        attributes="PCX SCREEN"
    )
    s_std = Showtime(
        session_id="3",
        show_time="04:00 PM",
        date_code="20260920",
        theatre_name="AAA Cinemas",
        theatre_code="AAAC",
        avail_status="1",
        attributes=""
    )

    # Empty filters should match all
    assert s_atmos.matches_formats([]) is True
    assert s_pcx.matches_formats([]) is True
    assert s_std.matches_formats([]) is True

    # Dolby matching
    assert s_atmos.matches_formats(["Dolby Atmos"]) is True
    assert s_atmos.matches_formats(["dolby"]) is True
    assert s_pcx.matches_formats(["Dolby Atmos"]) is False

    # PCX matching
    assert s_pcx.matches_formats(["PCX"]) is True
    assert s_atmos.matches_formats(["PCX"]) is False

    # 2D matching (matches standard screens and explicit 2D)
    assert s_std.matches_formats(["2D"]) is True
    assert s_atmos.matches_formats(["2D"]) is True  # standard atmos is 2D unless 3D stated

    # IMAX matching
    assert s_atmos.matches_formats(["IMAX"]) is False
    assert s_pcx.matches_formats(["IMAX"]) is False

    # Dolby Cinema 2D matching
    s_dolby_2d = Showtime(
        session_id="4",
        show_time="07:00 PM",
        date_code="20260920",
        theatre_name="AMB Cinemas",
        theatre_code="AMBH",
        avail_status="1",
        attributes="DOLBY CINEMA 2D"
    )
    assert s_dolby_2d.matches_formats(["Dolby Cinema 2D"]) is True
    assert s_atmos.matches_formats(["Dolby Cinema 2D"]) is True
    assert s_pcx.matches_formats(["Dolby Cinema 2D"]) is False

    # EPIQ matching
    s_epiq = Showtime(
        session_id="5",
        show_time="09:00 PM",
        date_code="20260920",
        theatre_name="AAA Cinemas: Ameerpet",
        theatre_code="AAAC",
        avail_status="1",
        attributes="EPIQ SCREEN DOLBY ATMOS"
    )
    assert s_epiq.matches_formats(["EPIQ"]) is True
    assert s_epiq.matches_formats(["Dolby Atmos"]) is True

    # P[XL] matching
    s_pxl = Showtime(
        session_id="6",
        show_time="10:00 PM",
        date_code="20260920",
        theatre_name="PVR Nexus Mall",
        theatre_code="PVRN",
        avail_status="1",
        attributes="P[XL] LASER ATMOS"
    )
    assert s_pxl.matches_formats(["P[XL]"]) is True
    assert s_pxl.matches_formats(["pxl"]) is True

    # ScreenX, ICE, LED, RealD 3D
    s_screenx = Showtime(session_id="7", show_time="11:00 AM", date_code="20260920", theatre_name="PVR", theatre_code="P", avail_status="1", attributes="SCREENX 2D")
    assert s_screenx.matches_formats(["ScreenX"]) is True

    s_ice = Showtime(session_id="8", show_time="02:00 PM", date_code="20260920", theatre_name="PVR", theatre_code="P", avail_status="1", attributes="ICE IMMERSIVE")
    assert s_ice.matches_formats(["ICE"]) is True

    s_led = Showtime(session_id="9", show_time="05:00 PM", date_code="20260920", theatre_name="AAA Cinemas", theatre_code="AAAC", avail_status="1", attributes="LED SCREEN")
    assert s_led.matches_formats(["LED Screen"]) is True

    s_reald = Showtime(session_id="10", show_time="08:00 PM", date_code="20260920", theatre_name="INOX", theatre_code="I", avail_status="1", attributes="REALD 3D")
    assert s_reald.matches_formats(["RealD 3D"]) is True


def test_state_manager_format_filtering():
    sm = StateManager()
    sm.is_first_run = False

    cfg = Config()
    cfg.format_filters = ["Dolby Atmos"]
    cfg.theatre_mode = "all"

    # Previous state has empty date
    sm.dates["2026-09-20"] = DateState(date_code="2026-09-20", available=True, theatres={})

    # New state has one Dolby show and one standard show
    th = Theatre(
        theatre_code="TH1",
        theatre_name="Sample Cinema",
        shows={
            "s1": Showtime(
                session_id="s1",
                show_time="10:00 AM",
                date_code="20260920",
                theatre_name="Sample Cinema",
                theatre_code="TH1",
                avail_status="1",
                attributes="DOLBY ATMOS"
            ),
            "s2": Showtime(
                session_id="s2",
                show_time="02:00 PM",
                date_code="20260920",
                theatre_name="Sample Cinema",
                theatre_code="TH1",
                avail_status="1",
                attributes="REGULAR SCREEN"
            ),
        }
    )

    current_dates = {"2026-09-20": DateState(date_code="2026-09-20", available=True, theatres={"TH1": th})}

    changes = sm.detect_changes(
        movie_title="Test Movie",
        current_dates=current_dates,
        current_booking_open=True,
        current_available_dates=["20260920"],
        config=cfg
    )

    # Should detect new theatre (since it has a Dolby show) and only 1 NEW_SHOW for s1
    show_changes = [c for c in changes if c.change_type == ChangeType.NEW_SHOW]
    assert len(show_changes) == 1
    assert "DOLBY ATMOS" in show_changes[0].details
    assert show_changes[0].show_time == "10:00 AM"
