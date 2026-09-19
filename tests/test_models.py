"""Unit tests for models."""

import pytest
from models import Change, ChangeType, DateState, Showtime, Theatre, TheatreMode


def test_showtime_serialization():
    st = Showtime(
        session_id="12345",
        show_time="10:00 AM",
        date_code="20260920",
        theatre_name="AMB Cinemas",
        theatre_code="AMBC",
        avail_status="1",
        attributes="2D ATMOS",
        booking_link="https://in.bookmyshow.com/..."
    )
    d = st.to_dict()
    assert d["session_id"] == "12345"
    assert d["show_time"] == "10:00 AM"

    restored = Showtime.from_dict(d)
    assert restored.session_id == st.session_id
    assert restored.theatre_name == st.theatre_name


def test_theatre_and_date_serialization():
    st = Showtime(
        session_id="s1",
        show_time="01:30 PM",
        date_code="20260921",
        theatre_name="Prasads",
        theatre_code="PRHN",
        avail_status="1"
    )
    th = Theatre(theatre_code="PRHN", theatre_name="Prasads", shows={"s1": st})
    ds = DateState(date_code="2026-09-21", available=True, theatres={"PRHN": th})

    data = ds.to_dict()
    assert data["date_code"] == "2026-09-21"
    assert "PRHN" in data["theatres"]
    assert "s1" in data["theatres"]["PRHN"]["shows"]

    restored = DateState.from_dict(data)
    assert restored.available is True
    assert "PRHN" in restored.theatres
    assert restored.theatres["PRHN"].shows["s1"].show_time == "01:30 PM"


def test_change_fingerprint():
    c1 = Change(
        change_type=ChangeType.NEW_SHOW,
        movie_title="The Paradise",
        date_str="2026-09-22",
        theatre_name="AMB Cinemas",
        details="New show added",
        show_time="8:30 PM"
    )
    c2 = Change(
        change_type=ChangeType.NEW_SHOW,
        movie_title="The Paradise",
        date_str="2026-09-22",
        theatre_name="AMB Cinemas",
        details="New show added",
        show_time="8:30 PM"
    )
    assert c1.fingerprint == c2.fingerprint
    assert "NEW_SHOW:The Paradise:2026-09-22:AMB Cinemas:8:30 PM" in c1.fingerprint

