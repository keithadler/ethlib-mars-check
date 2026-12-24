import MarsCheck.Spec

/-!
# The rules a vote from Mars is held to

Times are milliseconds from the start of the epoch the validator votes in, and may be negative. `D` is
the one-way delay. A vote is for slot `i` of the epoch and is signed at time `sign`, which can be any
moment at all: even before slot `i` begins.

Two things limit a vote.

* What Mars can know. A block published at time `t` is unknown on Mars before `t + D`, and nobody can
  name the root of a block they have not seen.
* What Earth accepts. The vote reaches Earth at `sign + D`, and the specification's
  `process_attestation` decides what a block may carry and what the vote earns.

They are the rules of `src/marscheck/model.py`, written again here so they can be proved about.
`tools/check_pyspec.py` compares that model with Ethereum's executable specification.
-/

namespace MarsCheck

/-- The two forks in force during the ephemeris. Only the attestation deadline differs here. -/
inductive Fork where
  | fulu
  | gloas

/-- `get_slot_component_duration_ms`, `specs/phase0/fork-choice.md`: rounded to the nearest millisecond. -/
def componentMs (bps : Nat) : Nat := (bps * slotDurationMs + 10000 / 2) / 10000

/-- When an attestation is due, after its slot starts. -/
def dueMs : Fork → Nat
  | .fulu => componentMs attestationDueBps
  | .gloas => componentMs attestationDueBpsGloas

/-- Integer square root, as `integer_squareroot` in the specification. -/
def isqrt (n : Nat) : Nat := (List.range (n + 1)).foldl (fun r k => if k * k ≤ n then k else r) 0

/-- The source flag is timely within `isqrt(SLOTS_PER_EPOCH)` slots. -/
def sourceWindowSlots : Nat := isqrt slotsPerEpoch

/-- First slot of an epoch whose block brings the epoch's votes on chain to two thirds, when everyone
votes on time: the block of slot `j` carries the votes of slots `0` to `j - 1`. -/
def justifyingSlot : Nat := (2 * slotsPerEpoch + 2) / 3

/-- The block of slot `k` can carry the vote: it comes after the voted slot, the vote has arrived when
its slot starts, and the vote's epoch is still the current or the previous one. -/
def CarriedBy (i : Nat) (sign D : Int) (k : Nat) : Prop :=
  i + minAttestationInclusionDelay ≤ k ∧ sign + D ≤ k * slotDurationMs ∧ k < 2 * slotsPerEpoch

/-! ## Any validator on Mars, whatever it signs and whenever -/

/-- The vote can be in a block at all: `assert is_matching_source`. The source is the first block of the
previous epoch, published one epoch before time zero. -/
def Includable (i : Nat) (sign D : Int) : Prop :=
  (∃ k, CarriedBy i sign D k) ∧ D - slotsPerEpoch * slotDurationMs ≤ sign

/-- The vote earns the source flag. -/
def SourceFlag (i : Nat) (sign D : Int) : Prop :=
  (∃ k, CarriedBy i sign D k ∧ k ≤ i + sourceWindowSlots) ∧ D - slotsPerEpoch * slotDurationMs ≤ sign

/-- The vote earns the target flag, which is what counts toward justifying the epoch. The target is the
first block of this epoch, published at time zero. -/
def TargetFlag (i : Nat) (sign D : Int) : Prop :=
  (∃ k, CarriedBy i sign D k) ∧ D ≤ sign

/-- The vote earns the head flag. It has to name the block of slot `i` and be in the very next one. -/
def HeadFlag (i : Nat) (sign D : Int) : Prop :=
  (∃ k, CarriedBy i sign D k ∧ k ≤ i + minAttestationInclusionDelay) ∧ i * slotDurationMs + D ≤ sign

/-! ## A validator that follows the honest validator guide -/

/-- It signs when it sees its slot's block, or at the deadline if that comes first
(`specs/phase0/validator.md`, "Attesting"). -/
def guideSign (f : Fork) (i D : Nat) : Int := i * slotDurationMs + min D (dueMs f)

/-- It takes the source from the state it has, so it must also have seen the block that justifies the
previous epoch. The target and head conditions are the ones above. -/
def GuideSourceFlag (f : Fork) (i D : Nat) : Prop :=
  SourceFlag i (guideSign f i D) D ∧
    ((justifyingSlot : Int) - slotsPerEpoch) * slotDurationMs ≤ guideSign f i D - D

/-- Whether the guide's vote for slot `i` earns the target flag, as a computation. -/
def guideTarget (f : Fork) (D i : Nat) : Bool :=
  decide ((D : Int) ≤ guideSign f i D ∧ guideSign f i D + D ≤ (2 * slotsPerEpoch - 1 : Nat) * slotDurationMs)

/-- In how many of the epoch's slots it does. -/
def guideTargetSlots (f : Fork) (D : Nat) : Nat := (List.range slotsPerEpoch).countP (guideTarget f D)

/-- Reward minus penalty over the epoch's slots, in the specification's weights, for a validator that
earns the target flag in `slots` of them and never another flag. A missed source or target is charged
its weight (`specs/altair/beacon-chain.md`, `get_flag_index_deltas`). -/
def netWeight (slots : Nat) : Int :=
  slots * ((timelyTargetWeight : Int) - timelySourceWeight)
    - (slotsPerEpoch - slots) * ((timelyTargetWeight : Int) + timelySourceWeight)

end MarsCheck
