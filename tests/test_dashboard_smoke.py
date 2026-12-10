"""Renders every dashboard page against a real database. Skipped unless QUANT90_DASHBOARD_DB is set,
e.g. QUANT90_DASHBOARD_DB=sqlite:///data/quant90.sqlite pytest tests/test_dashboard_smoke.py"""
import os
from pathlib import Path

import pytest

DB = os.environ.get("QUANT90_DASHBOARD_DB")
PAGES = ["Multi-sport terminal", "Provider monitor", "Match center", "Teams & H2H", "Odds movements", "Probability comparison", "Model performance",
         "Strategy lab", "Historical replay", "Data coverage & source health", "Prediction history"]


@pytest.mark.skipif(not DB, reason="needs a populated database")
@pytest.mark.parametrize("page", PAGES)
def test_page_renders(page, monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("QUANT90_DB_URL", DB)
    at = AppTest.from_file(str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py"), default_timeout=180)
    at.run()
    at.sidebar.radio[0].set_value(page).run()
    if page in ("Probability comparison", "Prediction history"):
        at.button[0].click().run()
    assert not at.exception
