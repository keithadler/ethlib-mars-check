#!/usr/bin/env python3
"""Ask Ethereum's executable specification the model's questions, and compare every answer.

For each fork this builds a chain with the specification's own `state_transition` (mainnet preset,
every slot filled, everyone else voting on time). Then, for each slot of an epoch and a range of
delays, it builds the vote a validator on Mars would send, using only blocks whose light has reached
Mars, and runs the specification's `process_attestation` on it at the slot it reaches Earth. The flags
that function sets are compared with `src/marscheck/model.py`. Signatures are not checked.

It also checks when a block is finalized, replays the inactivity leak, and measures message sizes.

Needs the generated specification on the path (see README, "Run it"):

    python tools/check_pyspec.py > results/pyspec_check.json
"""
import importlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import eth_consensus_specs  # noqa: E402
from eth_consensus_specs.test.helpers.attestations import (  # noqa: E402
    process_attestation, state_transition_with_full_block)
from eth_consensus_specs.test.helpers.genesis import create_genesis_state  # noqa: E402
from eth_consensus_specs.utils import bls  # noqa: E402

from marscheck import model  # noqa: E402

bls.bls_active = False
SPEC_JSON = model.load_spec()
VALIDATORS = 96          # three a slot; the rules do not depend on the number
EPOCH = 4                # the epoch the Mars validator votes in: the chain is finalizing by then


def log(*a):
    print(*a, file=sys.stderr, flush=True)


class Chain:
    """Post-states of a healthy chain, and what each slot's block looks like from a distance."""

    def __init__(self, spec, p):
        self.spec, self.p, n = spec, p, p.slots
        self.base = EPOCH * n
        self.after, self.root, self.finalized, self._pre, self._view = {}, {}, {}, {}, {}
        state = create_genesis_state(spec, [spec.MIN_ACTIVATION_BALANCE] * VALIDATORS, spec.MIN_ACTIVATION_BALANCE)
        for slot in range(1, (EPOCH + 3) * n + 1):
            block = state_transition_with_full_block(spec, state, True, False).message
            assert block.slot == slot
            self.root[slot] = spec.hash_tree_root(block)
            self.finalized[slot] = int(state.finalized_checkpoint.epoch)
            if (EPOCH - 1) * n <= slot < (EPOCH + 2) * n:
                self.after[slot] = state.copy()
            if slot % n == 0:
                log(f"  {spec.fork}: epoch {slot // n}, finalized {self.finalized[slot]}")

    def seen(self, ms):
        """Newest slot (absolute) whose block was published by `ms` after the epoch began."""
        return self.base + ms // self.p.slot_ms

    def pre(self, slot):
        """State a block at `slot` is applied to."""
        if slot not in self._pre:
            s = self.after[slot - 1].copy()
            self.spec.process_slots(s, slot)
            self._pre[slot] = s
        return self._pre[slot]

    def view(self, seen):
        """Source and target an honest node votes for in the epoch when `seen` is its newest block.

        The guide advances that block's state through the empty slots up to the assigned one. Only the
        epoch transition on the way changes either checkpoint, so advancing to the epoch's first slot
        gives the same answer for every slot of the epoch.
        """
        if seen not in self._view:
            spec, s = self.spec, self.after[seen]
            if seen < self.base:
                s = s.copy()
                spec.process_slots(s, self.base)
                target = self.root[seen]          # `start_slot == head_state.slot`: the head block itself
            else:
                target = self.root[seen] if seen == self.base else spec.get_block_root(s, EPOCH)
            self._view[seen] = (s.current_justified_checkpoint.copy(), target)
        return self._view[seen]

    def verdict(self, i, sign, D, source, target_root, head_root):
        """Send the vote and let the specification's `process_attestation` judge it."""
        spec, slot = self.spec, self.base + i
        lands = max(slot + 1, self.base - (-(sign + D) // self.p.slot_ms))
        if lands > self.base + 2 * self.p.slots:   # one slot past the window is enough to see the refusal
            lands = self.base + 2 * self.p.slots
        state = self.pre(lands)
        data = spec.AttestationData(slot=slot, index=0, beacon_block_root=head_root, source=source,
                                    target=spec.Checkpoint(epoch=EPOCH, root=target_root))
        if lands == self.base + 2 * self.p.slots:
            committee_state = self.pre(lands - 1)
        else:
            committee_state = state
        committee = spec.get_beacon_committee(committee_state, slot, 0)
        bits = spec.AggregationBits(data=[k == 0 for k in range(len(committee))])
        committees = spec.CommitteeBits()
        committees[0] = True
        vote = spec.Attestation(aggregation_bits=bits, data=data, committee_bits=committees)
        now = spec.get_current_epoch(state) == EPOCH
        flags = state.current_epoch_participation if now else state.previous_epoch_participation
        who = committee[0]
        flags[who] = spec.ParticipationFlags(0)
        try:
            process_attestation(spec, state, vote)
        except AssertionError:
            return model.Verdict(False)
        got = [bool(spec.has_flag(flags[who], f)) for f in
               (spec.TIMELY_SOURCE_FLAG_INDEX, spec.TIMELY_TARGET_FLAG_INDEX, spec.TIMELY_HEAD_FLAG_INDEX)]
        return model.Verdict(True, *got)

    def guide(self, i, D):
        p = self.p
        sign = i * p.slot_ms + min(D, p.due_ms)
        seen = self.seen(sign - D)
        source, target = self.view(seen)
        return self.verdict(i, sign, D, source, target, self.root[seen])

    def best(self, i, D):
        """Try each moment at which Mars learns something useful, naming only blocks it has seen."""
        p, spec, results = self.p, self.spec, []
        for sign in (D - p.epoch_ms, D, i * p.slot_ms + D):
            seen = min(self.seen(sign - D), self.base + i)
            start = self.base - p.slots
            assert seen >= start
            source = spec.Checkpoint(epoch=EPOCH - 1, root=self.root[start])
            target = self.root[self.base] if seen >= self.base else self.root[seen]
            results.append(self.verdict(i, sign, D, source, target, self.root[seen]))
        return max(results, key=lambda v: (v.net(p), v.includable))


def delays(p):
    """Every threshold in the model from both sides, and a spread across the real distances."""
    lim = model.limits_ms(p)
    edges = {x + d for who in lim.values() for x in who.values() for d in (-1, 0, 1)}
    # The guide's thresholds repeat every slot; 12 s steps with an offset catch each of them once.
    # Its node must still be inside the previous epoch, whose states are the ones kept.
    spread = {500, *range(9_000, 380_000, 24_000), 322_970, 323_000, 350_000, 377_000, 385_000}
    return sorted(edges | spread)


def leak(spec):
    """Replay the leak for silent validators with the specification's own epoch functions."""
    state = create_genesis_state(spec, [spec.MIN_ACTIVATION_BALANCE] * VALIDATORS, spec.MIN_ACTIVATION_BALANCE)
    epoch, epochs = 1, 0
    while state.validators[0].exit_epoch == spec.FAR_FUTURE_EPOCH:
        epoch += 1
        state.slot = spec.Slot(epoch * spec.SLOTS_PER_EPOCH + spec.SLOTS_PER_EPOCH - 1)
        spec.process_inactivity_updates(state)
        if not spec.is_in_inactivity_leak(state):
            continue
        epochs += 1
        _, penalties = spec.get_inactivity_penalty_deltas(state)
        for index, penalty in enumerate(penalties):
            spec.decrease_balance(state, spec.ValidatorIndex(index), penalty)
        spec.process_registry_updates(state)
        balance = int(state.balances[0])
        spec.process_effective_balance_updates(state)
    return {"epochs": epochs, "balance_gwei": balance}


def sizes(spec):
    """Serialized sizes, in bytes, of what a node or a light client has to receive."""
    size = lambda x: len(spec.serialize(x)) if hasattr(spec, "serialize") else len(x.encode_bytes())  # noqa: E731
    blobs = SPEC_JSON["values"]["MAX_BLOBS_PER_BLOCK_LATEST"]["value"]
    column = spec.DataColumnSidecar()
    for _ in range(blobs):
        column.column.append(spec.Cell())
        column.kzg_proofs.append(spec.KZGProof())
    return {"data_column_sidecar_at_max_blobs": size(column),
            "light_client_finality_update": size(spec.LightClientFinalityUpdate()),
            "light_client_update": size(spec.LightClientUpdate())}


def main():
    repo = Path(eth_consensus_specs.__file__).resolve().parents[4]
    sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    assert sha == SPEC_JSON["consensus_specs_commit"], "the executable spec is not the pinned one"
    out = {"consensus_specs_commit": sha, "preset": "mainnet", "forks": {}, "mismatches": []}
    for fork in model.FORKS:
        spec = importlib.import_module(f"eth_consensus_specs.{fork}.mainnet")
        p = model.Params.from_spec(SPEC_JSON, fork)
        chain = Chain(spec, p)
        checked, earned = 0, dict.fromkeys(("includable", "source", "target", "head"), 0)
        for name in ("guide", "best"):
            for D in delays(p):
                for i in range(p.slots):
                    if name == "guide" and i * p.slot_ms + min(D, p.due_ms) - D < -p.epoch_ms:
                        continue   # its newest block is older than the states kept
                    if name == "best" and D - p.epoch_ms + D < -p.epoch_ms:
                        continue
                    want, got = getattr(model, name)(p, i, D), getattr(chain, name)(i, D)
                    checked += 1
                    for k in earned:
                        earned[k] += getattr(got, k)
                    if want != got:
                        out["mismatches"].append(f"{fork} {name} slot {i} delay {D}: model {want}, spec {got}")
            log(f"  {fork} {name}: {checked} verdicts so far, {len(out['mismatches'])} mismatches")
        # First slot whose state finalizes the block (Fulu) or its payload (Gloas) of slot j.
        waits = []
        for j in range(p.slots):
            slot = chain.base + j
            held = lambda e: e * p.slots >= slot + (fork == "gloas")  # noqa: E731
            waits.append(next(s for s in sorted(chain.finalized) if s > slot and held(chain.finalized[s])) - slot)
        lo, hi = model.settlement_ms(p, 0)
        if (min(waits) * p.slot_ms, (max(waits) + 1) * p.slot_ms) != (lo, hi):
            out["mismatches"].append(f"{fork} finality: spec waits {min(waits)}-{max(waits)} slots, model {lo}-{hi} ms")
        out["forks"][fork] = {"verdicts_compared": checked, "of_which_the_spec_gave": earned,
                              "slots_to_finality": [min(waits), max(waits)]}
    replay, mine = leak(spec), model.leak(SPEC_JSON)
    out["leak"] = replay
    if any(replay[k] != mine[k] for k in replay):
        out["mismatches"].append(f"leak: spec {replay}, model {mine}")
    out["sizes_bytes"] = sizes(spec)
    json.dump(out, sys.stdout, indent=2)
    print()
    sys.exit(1 if out["mismatches"] else 0)


if __name__ == "__main__":
    main()
