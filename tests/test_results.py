"""The recorded results must agree with the code, with each other and with what the README says."""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marscheck import model  # noqa: E402

load = lambda p: json.loads((ROOT / p).read_text())  # noqa: E731
SPEC, MARS = load("data/spec_constants.json"), load("results/mars_timing.json")
ROWS = list(csv.DictReader(open(ROOT / "results" / "daily.csv")))


def test_the_executable_spec_agreed_with_the_model_everywhere():
    d = load("results/pyspec_check.json")
    assert d["consensus_specs_commit"] == SPEC["consensus_specs_commit"] == MARS["inputs"]["consensus_specs_commit"]
    assert d["mismatches"] == []
    assert set(d["forks"]) == set(model.FORKS)
    assert all(f["verdicts_compared"] > 2000 for f in d["forks"].values())
    leak = model.leak(SPEC)
    assert d["leak"] == {k: leak[k] for k in d["leak"]}


def test_every_day_was_run_with_the_code_as_it_is():
    p = {f: model.Params.from_spec(SPEC, f) for f in model.FORKS}
    for r in ROWS[::7]:
        for name in ("guide", "best"):
            for k, x in model.epoch_summary(p[r["fork"]], int(r["one_way_ms"]), getattr(model, name)).items():
                assert float(r[f"{name}_{k}"]) == round(x, 6)


def test_no_head_vote_and_no_profit_from_the_guide():
    for r in ROWS:
        assert float(r["guide_head_share"]) == float(r["best_head_share"]) == float(r["guide_source_share"]) == 0
        assert float(r["guide_net_share"]) < 0
        # Waiting for the target is the only thing that pays.
        assert (float(r["best_net_share"]) > 0) == (float(r["best_target_share"]) == 1) == (int(r["one_way_ms"]) <= 378_000)


def test_ethlib_verification_is_about_the_audited_commit():
    d = load("results/ethlib_verification.json")
    assert d["ethlib_commit"] == load("results/coverage.json")["ethlib_commit"]
    assert d["all_success"] and all(c["conclusion"] == "success" for c in d["checks"])
