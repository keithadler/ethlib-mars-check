#!/usr/bin/env python3
"""Run the Mars timing model over every day of the ephemeris and write results/."""
import csv
import datetime as dt
import json
import sys
from itertools import groupby
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marscheck import model, orbit  # noqa: E402

SPEC = model.load_spec()
P = {f: model.Params.from_spec(SPEC, f) for f in model.FORKS}
V = {k: x["value"] for k, x in SPEC["values"].items()}
DAYS = orbit.load(next((ROOT / "data").glob("horizons_mars_*.txt")))
SIZES = json.loads((ROOT / "results" / "pyspec_check.json").read_text())["sizes_bytes"]
GLOAS_FROM = dt.datetime.strptime(V["GLOAS_FORK_TIME"], "%Y-%m-%dT%H:%M:%SZ")

# Link rates of the Mars Reconnaissance Orbiter: J. Taylor, D. K. Lee, S. Shambayati, "Mars
# Reconnaissance Orbiter", DESCANSO Deep Space Communications ch. 6 (JPL),
# https://descanso.jpl.nasa.gov/monograph/series13/DeepCommo_Chapter6--141029.pdf
UPLINK_BPS = 2_000          # Earth to Mars, the highest command rate (table 6-5, p. 226)
DOWNLINK_BPS = 6_000_000    # Mars to Earth, at closest range


def fork_on(day: dt.date) -> str:
    """The fork in force at 00:00 UT, when the ephemeris row was taken."""
    return "gloas" if dt.datetime.combine(day, dt.time()) >= GLOAS_FROM else "fulu"


rows = []
for d in DAYS:
    p, D = P[fork_on(d.date)], d.one_way_ms
    g, b = model.epoch_summary(p, D, model.guide), model.epoch_summary(p, D, model.best)
    lo, hi = model.settlement_ms(p, D)
    rows.append({
        "date": d.date.isoformat(), "fork": p.fork, "one_way_ms": D, "elongation_deg": d.elongation_deg,
        "blackout": d.blackout,
        **{f"guide_{k}": round(x, 6) for k, x in g.items()},
        **{f"best_{k}": round(x, 6) for k, x in b.items()},
        "settle_min_ms": lo, "settle_max_ms": hi,
    })

with open(ROOT / "results" / "daily.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
    w.writeheader()
    w.writerows(rows)


def outcome(prefix: str) -> dict:
    """What a validator gets over the whole window, counting each day once."""
    col = lambda k: [r[f"{prefix}_{k}"] for r in rows]  # noqa: E731
    days = lambda k: sum(x > 0 for x in col(k))  # noqa: E731
    return {
        "days_with_a_target_vote": days("target_share"),
        "days_with_a_source_vote": days("source_share"),
        "days_with_a_head_vote": days("head_share"),
        "days_with_any_includable_vote": days("includable_share"),
        "days_with_a_net_gain": days("net_share"),
        "best_target_share": max(col("target_share")),
        "best_reward_share": max(col("reward_share")),
        "best_net_share": max(col("net_share")),
        "worst_net_share": min(col("net_share")),
    }


near, far = min(rows, key=lambda r: r["one_way_ms"]), max(rows, key=lambda r: r["one_way_ms"])
blackouts = [[r["date"] for r in g] for dark, g in groupby(rows, key=lambda r: r["blackout"]) if dark]
epoch_s = P["gloas"].epoch_ms / 1000
leak = model.leak(SPEC)
bps = lambda size, seconds: round(size * 8 / seconds, 1)  # noqa: E731

summary = {
    "inputs": {"consensus_specs_commit": SPEC["consensus_specs_commit"], "days": len(rows),
               "first_day": rows[0]["date"], "last_day": rows[-1]["date"],
               "gloas_from": V["GLOAS_FORK_TIME"], "days_by_fork": {f: sum(r["fork"] == f for r in rows) for f in P}},
    "one_way_light_time_ms": {"min": near["one_way_ms"], "min_date": near["date"],
                              "max": far["one_way_ms"], "max_date": far["date"]},
    "limits_ms": {f: model.limits_ms(p) for f, p in P.items()},
    "attestation_due_ms": {f: p.due_ms for f, p in P.items()},
    "guide": outcome("guide"),
    "best": outcome("best"),
    "blackout": {"cut_deg": orbit.BLACKOUT_ELONGATION_DEG, "days": sum(map(len, blackouts)),
                 "spans": [[b[0], b[-1], len(b)] for b in blackouts]},
    "settlement_see_finality_ms": {"fastest": min(r["settle_min_ms"] for r in rows if not r["blackout"]),
                                   "slowest": max(r["settle_max_ms"] for r in rows if not r["blackout"])},
    "leak": {**leak, "days": round(leak["epochs"] * epoch_s / 86400, 1),
             "epochs_until_finality_returns": {str(s): model.leak_epochs_until_finality(SPEC, s) for s in (0.35, 0.40, 0.45)}},
    "sampling": {"columns_per_slot": V["SAMPLES_PER_SLOT"], "of_columns": V["NUMBER_OF_COLUMNS"],
                 "earliest_arrival_ms": near["one_way_ms"]},
    "bandwidth_bps": {
        "uplink_earth_to_mars": UPLINK_BPS, "downlink_mars_to_earth": DOWNLINK_BPS,
        "sampled_columns_at_max_blobs": bps(V["SAMPLES_PER_SLOT"] * SIZES["data_column_sidecar_at_max_blobs"],
                                            P["gloas"].slot_ms / 1000),
        "all_blobs_at_max_blobs": bps(V["MAX_BLOBS_PER_BLOCK_LATEST"] * V["FIELD_ELEMENTS_PER_BLOB"] * 32,
                                      P["gloas"].slot_ms / 1000),
        "light_client": bps(SIZES["light_client_finality_update"]
                            + SIZES["light_client_update"] / V["EPOCHS_PER_SYNC_COMMITTEE_PERIOD"], epoch_s),
        "max_blobs_per_block": V["MAX_BLOBS_PER_BLOCK_LATEST"]},
    "light_client": {"sync_committee_period_hours": round(V["EPOCHS_PER_SYNC_COMMITTEE_PERIOD"] * epoch_s / 3600, 2),
                     "max_one_way_delay_hours": round(far["one_way_ms"] / 3.6e6, 3)},
}
(ROOT / "results" / "mars_timing.json").write_text(json.dumps(summary, indent=2) + "\n")
print(json.dumps(summary, indent=2))
