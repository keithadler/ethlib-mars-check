"""The ephemeris, and the angle at which the Sun cuts the link."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marscheck import orbit  # noqa: E402

DAYS = orbit.load(next((ROOT / "data").glob("horizons_mars_*.txt")))
OTHER = {d.date.isoformat(): d for d in orbit.load(ROOT / "data" / "horizons_other_years.txt")}


def test_one_row_a_day():
    assert len(DAYS) == 1527
    assert (DAYS[0].date.isoformat(), DAYS[-1].date.isoformat()) == ("2026-10-27", "2030-12-31")
    assert all((b.date - a.date).days == 1 for a, b in zip(DAYS, DAYS[1:]))


def test_light_time():
    assert orbit.AU_LIGHT_SECONDS == pytest.approx(499.004783836, abs=1e-8)
    near, far = min(DAYS, key=lambda d: d.one_way_ms), max(DAYS, key=lambda d: d.one_way_ms)
    assert (near.one_way_ms, near.date.isoformat()) == (322_981, "2029-03-30")
    assert (far.one_way_ms, far.date.isoformat()) == (1_269_726, "2030-06-29")


def test_the_blackout_cut_matches_the_pauses_nasa_announced():
    """Mars was close to 2 degrees from the Sun when NASA stopped and resumed sending commands.

    2015: https://lasp.colorado.edu/maven/2015/06/03/mars-missions-to-pause-commanding-in-june-due-to-sun/
    2019: https://www.jpl.nasa.gov/news/whats-mars-solar-conjunction-and-why-does-it-matter/
    2023: https://www.nasa.gov/solar-system/planets/mars/nasas-mars-fleet-will-still-conduct-science-while-lying-low/
    """
    for first, last in (("2015-06-07", "2015-06-21"), ("2019-08-28", "2019-09-07"), ("2023-11-11", "2023-11-25")):
        for edge in (first, last):
            assert OTHER[edge].elongation_deg == pytest.approx(orbit.BLACKOUT_ELONGATION_DEG, abs=0.2)


def test_blackout_days():
    dark = [d.date.isoformat() for d in DAYS if d.blackout]
    assert len(dark) == 33
    assert [x for x in dark if x < "2029"] == dark[:17] and dark[0] == "2028-03-13" and dark[16] == "2028-03-29"
    assert (dark[17], dark[-1]) == ("2030-05-18", "2030-06-02")


def test_mars_comes_closer_after_the_window():
    """So "never" is a statement about 2026 to 2030: under 216 s a vote can earn source and target."""
    closest = {y: min((d.one_way_ms, k) for k, d in OTHER.items() if k.startswith(y)) for y in ("2033", "2035")}
    assert closest == {"2033": (211_100, "2033-07-05"), "2035": (189_830, "2035-09-12")}
