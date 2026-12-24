"""Which Ethereum attestation duties can a validator on Mars still perform?

Every number comes from `data/spec_constants.json`, which `tools/extract_spec.py` reads out of
ethereum/consensus-specs. `tools/check_pyspec.py` runs the same questions through the executable
specification and compares the answers with this file, verdict by verdict.

One-way light time is D milliseconds. Mars learns of anything that happens on Earth D late, and
anything it sends needs D to arrive. Time is measured in milliseconds from the start of the epoch
the validator attests in, and slot `i` runs from 0 to 31.

Two validators are modeled:

* `guide` signs when the honest validator guide says to, from what its node has seen;
* `best` may sign at any moment and vote for anything it can know. Only the speed of light limits it,
  so a "no" there is a "no" for every validator on Mars.

Assumptions, all in the validator's favor: Earth's blocks are published the instant their slot
begins, nothing on Earth adds delay, every proposer on Earth includes a vote that has arrived by the
start of its slot, and the rest of the network votes on time, so the chain justifies every epoch.
Every slot has a block. (If the first slots of an epoch are empty, the target is an older block, and
Mars knows it one slot sooner for each empty slot.)
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from math import isqrt
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"

# The forks in force during the ephemeris, and the name of each one's attestation deadline.
FORKS = {"fulu": "ATTESTATION_DUE_BPS", "gloas": "ATTESTATION_DUE_BPS_GLOAS"}


def load_spec(path: Path | None = None) -> dict:
    return json.loads((path or DATA / "spec_constants.json").read_text())


@dataclass(frozen=True)
class Params:
    fork: str
    slot_ms: int
    due_ms: int               # attestation deadline after the slot starts
    slots: int                # slots per epoch
    source_window: int        # slots within which the source flag is timely
    head_window: int          # slots within which the head flag is timely
    w_source: int
    w_target: int
    w_head: int

    @property
    def epoch_ms(self) -> int:
        return self.slots * self.slot_ms

    @property
    def last_inclusion_slot(self) -> int:
        """Last slot whose block can carry the vote: the last slot of the next epoch."""
        return 2 * self.slots - 1

    @property
    def justifying_slot(self) -> int:
        """First slot of an epoch whose block brings the votes on chain to two thirds.

        With everyone voting on time, the block of slot j carries the votes of slots 0..j-1.
        """
        return (2 * self.slots + 2) // 3

    @property
    def weights(self) -> int:
        return self.w_source + self.w_target + self.w_head

    @classmethod
    def from_spec(cls, spec: dict, fork: str) -> "Params":
        v = {k: x["value"] for k, x in spec["values"].items()}
        slot_ms = v["SLOT_DURATION_MS"]
        return cls(
            fork=fork,
            slot_ms=slot_ms,
            # get_slot_component_duration_ms: rounded to the nearest millisecond
            due_ms=(v[FORKS[fork]] * slot_ms + 5_000) // 10_000,
            slots=v["SLOTS_PER_EPOCH"],
            source_window=isqrt(v["SLOTS_PER_EPOCH"]),
            head_window=v["MIN_ATTESTATION_INCLUSION_DELAY"],
            w_source=v["TIMELY_SOURCE_WEIGHT"],
            w_target=v["TIMELY_TARGET_WEIGHT"],
            w_head=v["TIMELY_HEAD_WEIGHT"],
        )


@dataclass(frozen=True)
class Verdict:
    """What one attestation earns. A block can carry it with no flag at all."""
    includable: bool
    source: bool = False
    target: bool = False
    head: bool = False

    def reward(self, p: Params) -> int:
        return self.source * p.w_source + self.target * p.w_target + self.head * p.w_head

    def net(self, p: Params) -> int:
        """Reward minus penalties, in the same weights. A missed source or target is charged its
        full weight; a missed head is not charged (altair `get_flag_index_deltas`)."""
        return self.reward(p) - (not self.source) * p.w_source - (not self.target) * p.w_target


def _verdict(p: Params, i: int, sign: int, D: int, source_ok: bool, target_ok: bool, head_ok: bool) -> Verdict:
    """Apply `process_attestation` to a vote for slot `i` signed at `sign`."""
    slot = max(i + 1, -(-(sign + D) // p.slot_ms))      # first block that can carry it
    if not source_ok or slot > p.last_inclusion_slot:   # `assert is_matching_source`, target epoch
        return Verdict(False)
    delay = slot - i
    return Verdict(True, source=delay <= p.source_window, target=target_ok,
                   head=target_ok and head_ok and delay == p.head_window)


def guide(p: Params, i: int, D: int) -> Verdict:
    """A validator that follows the honest validator guide (`phase0/validator.md`, "Attesting").

    It signs when it sees its slot's block or at the deadline, whichever comes first, and it votes
    from the state of the newest block it has, advanced to its slot.

    source -- the right source is the previous epoch's checkpoint. Its node gets that one once it
              has the block that brings two thirds of that epoch's votes on chain.
    target -- the root of this epoch's first block, so it must have seen that block.
    head   -- the root of its own slot's block, so it must have seen that one.
    """
    sign = i * p.slot_ms + min(D, p.due_ms)
    seen = sign - D
    return _verdict(p, i, sign, D,
                    source_ok=seen >= (p.justifying_slot - p.slots) * p.slot_ms,
                    target_ok=seen >= 0,
                    head_ok=seen >= i * p.slot_ms)


def best(p: Params, i: int, D: int) -> Verdict:
    """The best any validator on Mars can do for slot `i`, whatever it signs and whenever.

    It cannot name a block before light from it arrives. That is the only limit. The source is the
    first block of the *previous* epoch, so a validator that trusts the chain to justify can name it
    before seeing the justification, and even before its own slot begins.
    """
    knows_source, knows_target, knows_head = -p.epoch_ms + D, D, i * p.slot_ms + D
    options = [_verdict(p, i, sign, D, True, sign >= knows_target, sign >= knows_head)
               for sign in (knows_source, knows_target, knows_head)]
    return max(options, key=lambda v: (v.net(p), v.includable))


def epoch_summary(p: Params, D: int, who=guide) -> dict:
    """Averages over the 32 slots a validator can be assigned. Shares are of a perfect validator's."""
    vs = [who(p, i, D) for i in range(p.slots)]
    n, full = len(vs), len(vs) * p.weights
    return {
        "includable_share": sum(v.includable for v in vs) / n,
        "source_share": sum(v.source for v in vs) / n,
        "target_share": sum(v.target for v in vs) / n,
        "head_share": sum(v.head for v in vs) / n,
        "reward_share": sum(v.reward(p) for v in vs) / full,
        "net_share": sum(v.net(p) for v in vs) / full,
    }


def limits_ms(p: Params) -> dict:
    """The largest one-way delay at which each thing is still possible for some slot of the epoch."""
    s, n, last = p.slot_ms, p.slots, p.slots - 1
    signs = [i * s + p.due_ms for i in range(n)]
    # A later slot has seen more of the chain, but its vote also reaches Earth later.
    home = lambda sign: p.last_inclusion_slot * s - sign  # noqa: E731
    return {
        "guide": {
            "head": min(p.due_ms, p.head_window * s - p.due_ms),
            "source": p.source_window * s - p.due_ms,
            "target": max(min(x, home(x)) for x in signs),
            "includable": max(min(x + (n - p.justifying_slot) * s, home(x)) for x in signs),
        },
        "best": {
            "head": p.head_window * s // 2,
            "source": (n + last + p.source_window) * s // 2,
            "target": p.last_inclusion_slot * s // 2,
            "includable": (n + p.last_inclusion_slot) * s // 2,
        },
    }


def settlement_ms(p: Params, D: int) -> tuple[int, int]:
    """Fastest and slowest time from a transaction leaving Mars until Mars can see it finalized.

    It crosses (D), waits for a block (0 to 1 slot), and is final when the first checkpoint that
    contains it is: that checkpoint opens the next epoch, and the state finalizes it two epochs later.
    So a transaction in slot j waits 96 - j slots. Then the news crosses back (D).

    The first slot of an epoch differs by fork. Until Fulu that block is itself the checkpoint and
    holds the transaction: 64 slots. From Gloas the payload is separate, and the finalized execution
    block is the checkpoint's parent (`gloas/fork-choice.md`), so it waits the full 96.
    """
    n = p.slots
    waits = [3 * n - j for j in range(n)]
    if p.fork == "fulu":
        waits[0] = 2 * n
    return 2 * D + min(waits) * p.slot_ms, 2 * D + (max(waits) + 1) * p.slot_ms


def leak(spec: dict) -> dict:
    """The inactivity leak for a 32 ETH validator that never earns the target flag.

    Integer arithmetic and epoch order as in `process_epoch`: scores, penalties, the ejection check,
    then effective balances with their hysteresis. The ordinary missed-vote penalties are left out
    (they depend on the total stake and only bring ejection slightly closer).

    Returns the number of epochs of leak until its ejection starts, its balance then, and the share of
    the stake above which that happens. Below that share the absent stake shrinks under one third
    first, the chain finalizes again, and the leak ends.
    """
    v = {k: x["value"] for k, x in spec["values"].items()}
    inc = v["EFFECTIVE_BALANCE_INCREMENT"]
    down = inc // v["HYSTERESIS_QUOTIENT"] * v["HYSTERESIS_DOWNWARD_MULTIPLIER"]
    full = balance = effective = v["MIN_ACTIVATION_BALANCE"]
    score = epochs = 0
    while True:
        epochs += 1
        score += v["INACTIVITY_SCORE_BIAS"]
        balance -= effective * score // (v["INACTIVITY_SCORE_BIAS"] * v["INACTIVITY_PENALTY_QUOTIENT_BELLATRIX"])
        if effective <= v["EJECTION_BALANCE"]:
            break
        last_effective = effective
        if balance + down < effective:
            effective = balance - balance % inc
    # Justification needs present * 3 >= total * 2, i.e. share * effective <= (1 - share) * full / 2.
    share = full / (full + 2 * last_effective)
    return {"epochs": epochs, "balance_gwei": balance, "ejects_only_above_share": share}


def leak_epochs_until_finality(spec: dict, share: float) -> int:
    """Epochs of leak until a silent `share` of the stake has shrunk to one third of what remains."""
    v = {k: x["value"] for k, x in spec["values"].items()}
    inc = v["EFFECTIVE_BALANCE_INCREMENT"]
    down = inc // v["HYSTERESIS_QUOTIENT"] * v["HYSTERESIS_DOWNWARD_MULTIPLIER"]
    full = balance = effective = v["MIN_ACTIVATION_BALANCE"]
    score = epochs = 0
    while (1 - share) * full * 3 < 2 * ((1 - share) * full + share * effective):
        score += v["INACTIVITY_SCORE_BIAS"]
        balance -= effective * score // (v["INACTIVITY_SCORE_BIAS"] * v["INACTIVITY_PENALTY_QUOTIENT_BELLATRIX"])
        if balance + down < effective:
            effective = balance - balance % inc
        epochs += 1
        if effective <= v["EJECTION_BALANCE"]:
            break
    return epochs

