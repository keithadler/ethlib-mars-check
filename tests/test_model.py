"""The model's claims, each checked against the specification's own numbers.

`tools/check_pyspec.py` is the stronger check: it asks the executable specification. Its recorded
result is tested in `test_results.py`. These tests need nothing but this repository.
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from marscheck import model  # noqa: E402

SPEC = model.load_spec()
P = {f: model.Params.from_spec(SPEC, f) for f in model.FORKS}
FULU, GLOAS = P["fulu"], P["gloas"]
both = pytest.mark.parametrize("p", P.values(), ids=P)


def slots(p, D, flag, who):
    return [i for i in range(p.slots) if getattr(who(p, i, D), flag)]


def test_parameters_come_from_the_spec():
    assert (FULU.due_ms, GLOAS.due_ms) == (4000, 3000)     # 3333 and 2500 basis points of a slot, rounded
    for p in P.values():
        assert (p.slot_ms, p.slots, p.epoch_ms) == (12_000, 32, 384_000)
        assert (p.source_window, p.head_window) == (5, 1)  # isqrt(32) and 1
        assert (p.w_source, p.w_target, p.w_head) == (14, 26, 14)
        assert p.justifying_slot == 22                     # 22 of 32 slots is the first share over two thirds


def test_rules_still_carry_the_code_they_were_read_from():
    assert len(SPEC["rules"]) == 20
    assert all(r["code"] and ":" in r["source"] for r in SPEC["rules"].values())


@both
def test_validator_beside_earth_gets_everything(p):
    for who in (model.guide, model.best):
        s = model.epoch_summary(p, 500, who)
        assert s["reward_share"] == s["net_share"] == 1.0


@both
@pytest.mark.parametrize("who", ("guide", "best"))
@pytest.mark.parametrize("flag", ("head", "source", "target", "includable"))
def test_limits_are_exact(p, who, flag):
    """The closed forms agree with trying every slot, on both sides of the edge and far beyond it."""
    edge, fn = model.limits_ms(p)[who][flag], getattr(model, who)
    if who == "best" and flag == "source":
        # `best` picks the vote with the higher net result, so ask for the flag itself.
        fn = lambda p, i, D: model._verdict(p, i, D - p.epoch_ms, D, True, False, False)  # noqa: E731
    assert slots(p, edge, flag, fn)
    assert not slots(p, edge + 1, flag, fn)
    for D in range(edge + 1000, 1_300_000, 7_001):
        assert not slots(p, D, flag, fn)


def test_the_limits_the_readme_states():
    assert model.limits_ms(FULU)["guide"] == {"head": 4000, "source": 56_000, "target": 376_000, "includable": 436_000}
    assert model.limits_ms(GLOAS)["guide"] == {"head": 3000, "source": 57_000, "target": 375_000, "includable": 435_000}
    for p in P.values():
        assert model.limits_ms(p)["best"] == {"head": 6000, "source": 408_000, "target": 378_000, "includable": 570_000}


@both
def test_no_strategy_beats_best(p):
    """`best` tries three moments to sign. No other moment does better, on a one second grid."""
    for D in (1_000, 5_000, 90_000, 215_000, 217_000, 322_981, 377_000, 379_000, 407_000, 409_000, 569_000, 571_000):
        for i in (0, 1, 15, 26, 27, 30, 31):
            top = model.best(p, i, D).net(p)
            for sign in range(D - p.epoch_ms, 2 * p.epoch_ms, 1000):
                v = model._verdict(p, i, sign, D, True, sign >= D, sign >= i * p.slot_ms + D)
                assert v.net(p) <= top


@both
def test_what_a_mars_validator_gets_at_the_closest_day(p):
    D = 322_981
    g = [model.guide(p, i, D) for i in range(p.slots)]
    assert [i for i, v in enumerate(g) if v.target] == [27, 28, 29, 30, 31]
    assert not any(v.source or v.head for v in g)
    assert sum(v.net(p) for v in g) == 5 * (26 - 14) - 27 * (26 + 14) == -1020
    b = [model.best(p, i, D) for i in range(p.slots)]
    assert all(v.target and not v.source and not v.head for v in b)
    assert sum(v.net(p) for v in b) == 32 * (26 - 14) == 384


def test_a_missed_head_is_not_charged_but_a_missed_source_or_target_is():
    assert model.Verdict(True, source=True, target=True).net(GLOAS) == 14 + 26
    assert model.Verdict(True, target=True).net(GLOAS) == 26 - 14
    assert model.Verdict(False).net(GLOAS) == -(14 + 26)


def test_settlement():
    # Two crossings, a wait of 0 to 1 slot for a block, and 64-95 slots (Fulu) or 65-96 (Gloas) to finality.
    assert model.settlement_ms(FULU, 100_000) == (200_000 + 64 * 12_000, 200_000 + 96 * 12_000)
    assert model.settlement_ms(GLOAS, 100_000) == (200_000 + 65 * 12_000, 200_000 + 97 * 12_000)


def test_leak():
    got = model.leak(SPEC)
    assert (got["epochs"], got["balance_gwei"]) == (4686, 16_745_200_776)
    # Mars has to hold about 48.5% for the leak to reach ejection. Just below, finality comes back first.
    share = got["ejects_only_above_share"]
    assert share == pytest.approx(0.4848, abs=1e-4)
    assert model.leak_epochs_until_finality(SPEC, share - 0.001) < got["epochs"] - 1
    # A third or less never stops finality at all.
    assert model.leak_epochs_until_finality(SPEC, 0.333) == 0
    assert [model.leak_epochs_until_finality(SPEC, s) for s in (0.35, 0.40, 0.45)] == [1569, 2948, 4044]
