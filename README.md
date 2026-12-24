# ethlib-mars-check

Two questions about [ethereum/EthLib](https://github.com/ethereum/EthLib), the formally verified
Ethereum primitives written in Lean:

1. Does it cover Ethereum?
2. Would anything in it, or in the Ethereum protocol it serves, fail between Mars and Earth?

![Verdict](images/4-verdict.png)

## Short answers

**It now covers most of what I looked for.** I checked a 16-item list of Ethereum building blocks (my
own list, in `src/marscheck/audit.py`) against EthLib's source on December 24, 2026. 15 are defined in
it, from BLS signatures and KZG proofs to the EVM, the beacon state transition and fork choice. The one
that is not is XMSS, the post-quantum signature scheme, which EthLib removed on December 4, 2026.
Defined is not the same as proved correct: see [the audit](#the-ethlib-audit).

**The library does not care about Mars.** Nothing in its source can read a clock, a network or
randomness (`results/coverage.json`, `time_and_io` is empty). Verifying a signature or a KZG proof gives
the same answer 20 light-minutes away.

**Ethereum's consensus timing does.** Each validator votes once per epoch (32 slots, 6.4 minutes). A
vote has three parts that earn a reward: the source, the target and the head. From October 27, 2026 to
December 31, 2030:

| what | a validator that follows the guide | the best any validator could do |
| --- | --- | --- |
| Head vote possible | within 3 s of Earth | within 6 s |
| Source vote possible | within 57 s | within 408 s |
| Target vote possible | within 375 s | within 378 s |
| Source and target in one vote | within 57 s | within 216 s |
| Days with a target vote | 119 of 1,527 (7.8%) | 123 (8.1%) |
| Slots that earn it on those days | at most 5 of 32 | all 32 |
| Days with a head vote | none | none |
| Attestation rewards minus penalties, at best | **a 59% loss** | **a 22% gain** |
| The same, on most days | a 74% loss | a 74% loss |

The nearest Mars gets in that time is 323 s (5.4 minutes, on March 29 to 30, 2029). The farthest is 1,270 s (21.2
minutes). Gains and losses are shares of what a perfect validator earns from attesting.

* **Following the guide** means signing when your slot's block arrives, or at the deadline if it has not:
  3 seconds into the slot. (The table uses the rules of the Gloas fork, which mainnet is scheduled to
  adopt on January 26, 2027. Until then the deadline is 4 seconds, and the three limits are 4, 56 and
  376 s.)
* **The best any validator could do** is to ignore the deadline. Mars waits until it has seen the epoch's
  first block, then signs. The vote reaches Earth minutes late, but a block may still carry it until the
  end of the next epoch. That works from January 24 to March 19, 2027 and from February 25 to May 3, 2029,
  if proposers on Earth pick up votes that old. Only the speed of light limits this column, so a "none"
  there holds for every strategy.

| what else | result |
| --- | --- |
| A transaction sent from Mars, seen finalized from Mars | 24 to 62 minutes |
| A light client on Mars | works: 5 to 21 minutes behind, about 32 bit/s |
| Data-availability sampling before the vote is due | fails: columns arrive 323 s late at best, the vote is due in 3 |
| A full node at the blob cap (21 blobs a block) | fails on today's link: 235 kbit/s for its sampled columns alone, against 2 kbit/s |
| Days with the Sun in the way | 33, in two stretches (March 13 to 29, 2028; May 18 to June 2, 2030) |

## Proved in Lean

The limits above are theorems. `lean/` is a small core-Lean project (no Mathlib, Lean 4.29.1). Its
definitions restate the specification's attestation rules. Its inputs are generated, not typed in:
`tools/gen_lean.py` writes `Spec.lean` from the spec constants and `Ephemeris.lean` from the NASA/JPL
data.

| theorem | statement |
| --- | --- |
| `no_target_past_378s`, `target_at_378s` | past 378 s one way, no vote earns the target flag, whatever is signed and whenever; at 378 s every slot still can |
| `no_source_past_408s`, `source_at_408s` | the same for the source flag at 408 s, where the last slot still can |
| `no_head_past_6s`, `not_both_past_216s` | no head flag past 6 s, no vote with both source and target past 216 s |
| `nothing_past_570s` | past 570 s no block on Earth can even carry a vote from Mars |
| `never_head_never_both` | on no day of the ephemeris can any vote earn the head flag, or source and target together |
| `guide_target_gloas`, `guide_target_fulu` | following the guide, a target vote is possible exactly up to 375 s (Gloas) or 376 s (Fulu) |
| `guide_never_source` | following the guide, there is no source vote on any day |
| `days_target_possible`, `days_guide_target` | 123 days for any strategy, 119 following the guide |
| `guide_at_most_5_slots`, `guide_always_loses` | at 322.981 s or more the guide earns the target in at most 5 of 32 slots, and nets at most −1020 of 1728: a 59% loss |
| `waiting_nets` | signing late in all 32 slots nets +384 of 1728: 22% |

They are checked three ways:

* `lake build` compiles them. They contain no `sorry` and no `native_decide`, and rest only on Lean's
  standard axioms (`propext`, `Quot.sound` and, in the two exactness theorems, `Classical.choice`).
* `leanchecker`, which ships with Lean, replays every declaration through the kernel.
* `tests/test_lean_data.py` confirms that the Lean inputs and the numbers in the theorems equal the
  Python model's.

The theorems are about the rules as written in `lean/MarsCheck/Rules.lean`. The next section is the
evidence that those are Ethereum's rules. The Lean is my own, separate from EthLib's.

## Checked against Ethereum's executable specification

`tools/check_pyspec.py` asks the same questions of the
[consensus-specs](https://github.com/ethereum/consensus-specs) Python specification, version 1.7.3. For
both forks it builds a healthy chain with the specification's own `state_transition`, builds the vote a
Mars validator would send from the blocks it could have seen, and runs `process_attestation` on it. It
does this for all 32 slots at every limit in the table, one millisecond either side, and at delays in
between.

**5,690 votes compared, 0 disagreements** (`results/pyspec_check.json`). They are not all refusals: the
specification gave 3,325 of them the target flag, 1,645 the source flag and 576 the head flag. The same
run confirms how many slots a block waits to be finalized (64 to 95 under Fulu, 65 to 96 under Gloas) and
replays the inactivity leak to the same epoch and the same balance, to the gwei. Signatures were switched
off, and each chain had 96 validators, three to a slot: the rules do not depend on the number.

## How the Mars part works

* `tools/extract_spec.py` reads every protocol number and rule out of a clone of consensus-specs (v1.7.3,
  commit `f6c5571616b2e22b1975a7da6757a026f909c49b`) with its line number. It stops if the code a rule is
  read from is not there. Output: `data/spec_constants.json`.
* `data/horizons_mars_*.txt` is the raw reply of [NASA/JPL Horizons](https://ssd.jpl.nasa.gov/horizons/)
  for Mars as seen from the center of the Earth, one row a day at 00:00 UT. Light time is the range times
  499.004783836 s/AU.
* `src/marscheck/model.py` applies the rules to a validator `D` milliseconds away:
  * a block can carry a vote until the last slot of the next epoch (`deneb/beacon-chain.md`,
    `process_attestation`);
  * the target is the root of the epoch's first block, so nobody on Mars can name it before its light
    arrives. **This is what sets the 375 to 378 s limits;**
  * the source must equal the justified checkpoint, or no block may carry the vote. Its flag also needs
    inclusion within `isqrt(32)` = 5 slots, and the head flag within 1 slot;
  * a missed source or target costs its full weight. A missed head costs nothing (`altair/beacon-chain.md`).
* `tools/run_model.py` runs it over all 1,527 days. `tools/make_images.py` draws the images from the
  results.

## What this does not show

* **"None" means 2026 to 2030.** Mars comes closer later: 211 s on July 5, 2033 and 190 s on September 12,
  2035. Under 216 s, some votes could earn source and target together. Head votes stay out of reach.
* **It assumes a healthy network, and reads it in the validator's favor.** Every slot has a block, blocks
  appear the instant their slot starts, everyone else votes on time, proposers include whatever has
  arrived, and Earth adds no delay of its own. If the first slots of an epoch are empty, the target is an
  older block and Mars learns it 12 s sooner for each one.
* **Only attestations are scored.** Block proposals, sync committees and the payload committee that Gloas
  adds have deadlines of seconds, so they are worse, but they are not modeled.
* **The inactivity leak applies only if Mars holds more than a third of the stake.** Then finality stops
  and silent validators bleed. If Mars holds more than about 48.5%, they are ejected after 4,686 epochs
  (20.8 days). With less, the leak shrinks Mars's share below a third first and finality comes back: after
  1,569 epochs at 35%, 2,948 at 40%, 4,044 at 45%.
* **The link is one orbiter's.** 2,000 bit/s is the highest command rate to NASA's Mars Reconnaissance
  Orbiter. The way home is far faster, up to 6 Mbit/s
  ([DESCANSO, chapter 6](https://descanso.jpl.nasa.gov/monograph/series13/DeepCommo_Chapter6--141029.pdf)).
  A dedicated Earth-to-Mars network would change this. Real blocks also carry fewer blobs than the cap.
* **The Sun cut is approximate.** I count a day as dark when Mars is within 2 degrees of the Sun. NASA
  described its 2015 pause in commands
  [the same way](https://lasp.colorado.edu/maven/2015/06/03/mars-missions-to-pause-commanding-in-june-due-to-sun/),
  and its [2019](https://www.jpl.nasa.gov/news/whats-mars-solar-conjunction-and-why-does-it-matter/) and
  [2023](https://www.nasa.gov/solar-system/planets/mars/nasas-mars-fleet-will-still-conduct-science-while-lying-low/)
  pauses also began and ended within 0.2 degrees of that (`tests/test_orbit.py`).
* **The Gloas date is a schedule.** It is epoch 505600 in the specification's mainnet configuration. No
  later fork has a date there.
* **Distances run from planet center to planet center**, once a day. Standing on the near sides saves about
  0.03 s, and the true closest moment is 0.01 s nearer than the closest daily row.
* **Only Ethereum's consensus timing is modeled.** Not rollups, and not a design built for the distance.

## The EthLib audit

`src/marscheck/audit.py` reads a checkout of EthLib. A row is "yes" only when the library's own code, not
a comment, a test or a proof, contains a definition of that thing. The file and line are recorded.

At commit `b8a0cbcdca92afe9330df92344cfd8aea1958857` (December 24, 2026):

* 15 of 16 checklist items are defined, among 6,972 definitions and 649 exported C symbols. At the commit
  this repository first used (`bf91b3b0`, October 2026) it was 8 of 16.
* The source has no `sorry`, no `axiom` and no `native_decide`.
* **Defined is not proved.** EthLib's own
  [SOUNDNESS.md](https://github.com/ethereum/EthLib/blob/b8a0cbcdca92afe9330df92344cfd8aea1958857/SOUNDNESS.md)
  counts 1,684 consensus rules that some theorem mentions at the newest fork, and 107 whose main contract
  is proved.
* **I did not rebuild its proofs.** EthLib's own CI did, at this commit, and every job I list in
  `results/ethlib_verification.json` succeeded, including the proof builds and a `leanchecker` replay.

![Coverage](images/1-what-ethlib-covers.png)

## Run it

```sh
(cd lean && lake build)                     # the proofs (core Lean, no Mathlib)
(cd lean && lake env leanchecker MarsCheck.Spec MarsCheck.Rules MarsCheck.Ephemeris MarsCheck.Theorems)

python3 -m venv .venv && .venv/bin/pip install matplotlib numpy pytest
.venv/bin/python tools/run_model.py         # results/daily.csv and results/mars_timing.json
.venv/bin/python tools/make_images.py
.venv/bin/python -m pytest
```

To rebuild the inputs from their sources as well:

```sh
git clone https://github.com/ethereum/consensus-specs && git -C consensus-specs checkout v1.7.3
git clone https://github.com/ethereum/EthLib && git -C EthLib checkout b8a0cbcdca92afe9330df92344cfd8aea1958857
.venv/bin/python tools/extract_spec.py consensus-specs > data/spec_constants.json
.venv/bin/python tools/gen_lean.py
PYTHONPATH=src .venv/bin/python -m marscheck.audit EthLib > results/coverage.json
```

The comparison with the executable specification needs its own environment (Python 3.13) and takes
about 5 minutes:

```sh
python3.13 -m venv spec-env && spec-env/bin/pip install "./consensus-specs[test]"
(cd consensus-specs && ../spec-env/bin/python -m pysetup.generate_specs --all-forks)
PYTHONPATH=consensus-specs/tests/core/pyspec:consensus-specs \
  spec-env/bin/python tools/check_pyspec.py > results/pyspec_check.json
```

![Light time](images/2-light-time-vs-the-clock.png)
![Who counts](images/3-who-counts.png)

## License

MIT. EthLib is CC0. The consensus specifications are CC0. Horizons data is from NASA/JPL.
