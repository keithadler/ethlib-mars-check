"""Earth to Mars one-way light time, from NASA/JPL Horizons.

`data/horizons_mars_*.txt` is the raw reply of the Horizons API for Mars (499) as seen from the center
of the Earth (500@399), one row per day at 00:00 UT, quantities 20 (range) and 23 (Sun-Observer-Target
elongation). Nothing here is a model of the orbits.

The range is the apparent one: light that arrives now left Mars that long ago. The trip in the other
direction differs by the distance Mars moves meanwhile, under 0.1 s, and is not modeled.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass
from pathlib import Path

# 149,597,870.7 km (IAU 2012) / 299,792.458 km/s
AU_LIGHT_SECONDS = 149_597_870.7 / 299_792.458

# Near solar conjunction the Sun's corona garbles the link, and NASA stops sending commands. In 2015 it
# paused from about June 7 to June 21, while "the sun will be within two degrees of Mars in Earth's sky"
# (https://lasp.colorado.edu/maven/2015/06/03/mars-missions-to-pause-commanding-in-june-due-to-sun/).
# The 2019 and 2023 pauses also began and ended near 2 degrees on Horizons (tests/test_orbit.py).
BLACKOUT_ELONGATION_DEG = 2.0

_ROW = re.compile(
    r"^\s*(\d{4}-[A-Za-z]{3}-\d{2}) \d{2}:\d{2},[^,]*,[^,]*,\s*([\d.]+),\s*([-\d.]+),\s*([\d.]+),"
)


@dataclass(frozen=True)
class Day:
    date: dt.date
    delta_au: float
    elongation_deg: float

    @property
    def one_way_s(self) -> float:
        return self.delta_au * AU_LIGHT_SECONDS

    @property
    def one_way_ms(self) -> int:
        return round(self.one_way_s * 1000)

    @property
    def blackout(self) -> bool:
        return self.elongation_deg <= BLACKOUT_ELONGATION_DEG


def load(path: str | Path) -> list[Day]:
    days: list[Day] = []
    inside = False
    for line in Path(path).read_text().splitlines():
        if line.startswith("$$SOE"):
            inside = True
        elif line.startswith("$$EOE"):
            break
        elif inside:
            m = _ROW.match(line)
            if not m:
                raise ValueError(f"unparsed Horizons row: {line!r}")
            d = dt.datetime.strptime(m.group(1), "%Y-%b-%d").date()
            days.append(Day(d, float(m.group(2)), float(m.group(4))))
    if not days:
        raise ValueError("no ephemeris rows found")
    return days
