"""Unit tests for BookMyShow JSON parser."""

import pytest
from bms_client import BookMyShowClient


def test_format_date_code():
    client = BookMyShowClient()
    assert client._format_date_code("2026-09-20") == "20260920"
    assert client._format_date_code("2026/09/20") == "20260920"
    assert client._format_date_code("20260920") == "20260920"


def test_parse_initial_state():
    client = BookMyShowClient()
    mock_html = """
    <html>
      <head><title>Test</title></head>
      <body>
        <script>window.__INITIAL_STATE__ = {"appConfig": {"ads": true}, "showtimesFunctionalApi": {"queries": {"fetchPrimaryDynamic": {"data": {"data": {"showtimeWidgets": []}}}}}};</script>
      </body>
    </html>
    """
    state = client._parse_initial_state(mock_html)
    assert state is not None
    assert "appConfig" in state
    assert state["appConfig"]["ads"] is True
    assert "showtimesFunctionalApi" in state

