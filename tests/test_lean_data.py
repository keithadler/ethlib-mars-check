"""The Lean files must be built from the same inputs as the Python model, and say the same numbers."""
import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEAN = ROOT / "lean" / "MarsCheck"
sys.path.insert(0, str(ROOT / "src"))

from marscheck import model  # noqa: E402

ROWS = list(csv.DictReader(open(ROOT / "results" / "daily.csv")))
MARS = json.loads((ROOT / "results" / "mars_timing.json").read_text())
SPEC = json.loads((ROOT / "data" / "spec_constants.json").read_text())


def test_ephemeris_in_lean_is_the_csv():
    text = (LEAN / "Ephemeris.lean").read_text()
    body = re.search(r"def oneWayMs : List Nat :=\s*\[(.*?)\]", text, re.S).group(1)
    assert [int(x) for x in re.findall(r"\d+", body)] == [int(r["one_way_ms"]) for r in ROWS]
    fulu = int(re.search(r"def fuluDays : Nat := (\d+)", text).group(1))
    assert [r["fork"] for r in ROWS] == ["fulu"] * fulu + ["gloas"] * (len(ROWS) - fulu)


def test_spec_constants_in_lean_are_the_json():
    text = (LEAN / "Spec.lean").read_text()
    assert SPEC["consensus_specs_commit"] in text
    found = re.findall(r"/-- `(\w+)`, `[^`]+` -/\ndef (\w+) : Nat := (\d+)", text)
    assert len(found) == 8
    for key, _, value in found:
        assert int(value) == SPEC["values"][key]["value"], key


def test_lean_theorems_state_the_python_results():
    thm = (LEAN / "Theorems.lean").read_text()
    said = lambda name: re.search(rf"theorem {name}\b(.*?):= ", thm, re.S).group(1)  # noqa: E731
    lim = MARS["limits_ms"]
    for fork in ("fulu", "gloas"):
        best, guide = lim[fork]["best"], lim[fork]["guide"]
        assert f"{best['target']} < D" in said("no_target_past_378s")
        assert f"{best['source']} < D" in said("no_source_past_408s")
        assert f"{best['head']} < D" in said("no_head_past_6s")
        assert f"{best['includable']} < D" in said("nothing_past_570s")
        assert f"D ≤ {guide['target']}" in said(f"guide_target_{fork}")
        assert 60_000 - MARS["attestation_due_ms"][fork] == guide["source"]
    assert "D ≤ 60000 - dueMs f" in said("guide_source_needs_57s")
    assert f"= {MARS['guide']['days_with_a_target_vote']}" in said("days_guide_target")
    assert f"= {MARS['best']['days_with_a_target_vote']}" in said("days_target_possible")
    assert f"= {sum(int(r['one_way_ms']) <= 408_000 for r in ROWS)}" in said("days_source_possible")
    assert f"{MARS['one_way_light_time_ms']['min']} ≤ D" in said("every_day_at_least")
    full = 32 * model.Params.from_spec(SPEC, "gloas").weights
    assert f"= {full}" in said("guide_always_loses") and "≤ -1020" in said("guide_always_loses")
    assert abs(MARS["guide"]["best_net_share"] - -1020 / full) < 1e-6
    assert "= 384" in said("waiting_nets") and abs(MARS["best"]["best_net_share"] - 384 / full) < 1e-6


def test_the_proofs_use_no_shortcut():
    for f in LEAN.parent.rglob("*.lean"):
        if ".lake" not in f.parts:
            assert not re.search(r"\b(sorry|axiom|native_decide|unsafe)\b", f.read_text()), f
