import MarsCheck.Rules
import MarsCheck.Ephemeris

namespace MarsCheck

/-- Plain numbers for `omega`. -/
theorem numbers : slotDurationMs = 12000 ∧ slotsPerEpoch = 32 ∧ minAttestationInclusionDelay = 1 ∧
    sourceWindowSlots = 5 ∧ justifyingSlot = 22 ∧ dueMs .fulu = 4000 ∧ dueMs .gloas = 3000 := by
  decide

theorem due_bounds (f : Fork) : 3000 ≤ dueMs f ∧ dueMs f ≤ 4000 := by
  cases f <;> decide

/-! ## Limits set by the speed of light, for any validator on Mars -/

/-- Past 378 seconds no vote from Mars earns the target flag, whatever is signed and whenever. -/
theorem no_target_past_378s (i : Nat) (sign D : Int) (hD : 378000 < D) : ¬ TargetFlag i sign D := by
  obtain ⟨h1, h2, h3, -, -, -, -⟩ := numbers
  rintro ⟨⟨k, hk⟩, hs⟩
  unfold CarriedBy at hk
  rw [h1, h2, h3] at hk
  omega

/-- The bound is exact, and at it every slot of the epoch still works: sign as soon as the target is
known, and the vote arrives for the last block that may carry it. -/
theorem target_at_378s (i : Nat) (hi : i < slotsPerEpoch) : TargetFlag i 378000 378000 := by
  obtain ⟨h1, h2, h3, -, -, -, -⟩ := numbers
  rw [h2] at hi
  refine ⟨⟨63, ?_⟩, by omega⟩
  unfold CarriedBy
  rw [h1, h2, h3]
  omega

/-- Past 408 seconds no vote from Mars earns the source flag. -/
theorem no_source_past_408s (i : Nat) (sign D : Int) (hi : i < slotsPerEpoch) (hD : 408000 < D) :
    ¬ SourceFlag i sign D := by
  obtain ⟨h1, h2, h3, h4, -, -, -⟩ := numbers
  rintro ⟨⟨k, hk, hw⟩, hs⟩
  unfold CarriedBy at hk
  rw [h1, h2, h3] at hk
  rw [h2] at hi
  rw [h4] at hw
  rw [h1, h2] at hs
  omega

/-- That bound is exact too, for the last slot of the epoch and a vote signed before the slot begins. -/
theorem source_at_408s : SourceFlag 31 24000 408000 := by
  obtain ⟨h1, h2, h3, h4, -, -, -⟩ := numbers
  refine ⟨⟨36, ?_, by rw [h4]; omega⟩, by rw [h1, h2]; omega⟩
  unfold CarriedBy
  rw [h1, h2, h3]
  omega

/-- A head vote needs Mars within 6 seconds. -/
theorem no_head_past_6s (i : Nat) (sign D : Int) (hD : 6000 < D) : ¬ HeadFlag i sign D := by
  obtain ⟨h1, h2, h3, -, -, -, -⟩ := numbers
  rintro ⟨⟨k, hk, hw⟩, hs⟩
  unfold CarriedBy at hk
  rw [h1, h2, h3] at hk
  rw [h3] at hw
  rw [h1] at hs
  omega

/-- Past 570 seconds no block on Earth can even carry a vote from Mars. -/
theorem nothing_past_570s (i : Nat) (sign D : Int) (hD : 570000 < D) : ¬ Includable i sign D := by
  obtain ⟨h1, h2, h3, -, -, -, -⟩ := numbers
  rintro ⟨⟨k, hk⟩, hs⟩
  unfold CarriedBy at hk
  rw [h1, h2, h3] at hk
  rw [h1, h2] at hs
  omega

/-- No vote earns the source and the target flag together past 216 seconds. -/
theorem not_both_past_216s (i : Nat) (sign D : Int) (hi : i < slotsPerEpoch) (hD : 216000 < D) :
    ¬ (SourceFlag i sign D ∧ TargetFlag i sign D) := by
  obtain ⟨h1, h2, h3, h4, -, -, -⟩ := numbers
  rintro ⟨⟨⟨k, hk, hw⟩, -⟩, ⟨-, hs⟩⟩
  unfold CarriedBy at hk
  rw [h1, h2, h3] at hk
  rw [h2] at hi
  rw [h4] at hw
  omega

/-! ## A validator that follows the guide -/

/-- `guideTarget` computes the target flag of the guide's vote. -/
theorem guideTarget_iff (f : Fork) (D i : Nat) (hi : i < slotsPerEpoch) :
    guideTarget f D i = true ↔ TargetFlag i (guideSign f i D) D := by
  obtain ⟨h1, h2, h3, -, -, -, -⟩ := numbers
  rw [h2] at hi
  unfold guideTarget TargetFlag CarriedBy
  rw [decide_eq_true_iff, h1, h2, h3]
  constructor
  · rintro ⟨a, b⟩
    exact ⟨⟨63, by omega, by omega, by omega⟩, a⟩
  · rintro ⟨⟨k, _, b, c⟩, a⟩
    exact ⟨a, by omega⟩

/-- Under Gloas some slot earns the target flag exactly when the delay is at most 375 seconds. -/
theorem guide_target_gloas (D : Nat) :
    (∃ i, i < slotsPerEpoch ∧ guideTarget .gloas D i = true) ↔ D ≤ 375000 := by
  obtain ⟨h1, h2, -, -, -, -, h7⟩ := numbers
  unfold guideTarget guideSign
  simp only [decide_eq_true_iff]
  rw [h1, h2, h7]
  constructor
  · rintro ⟨i, hi, a, _⟩; omega
  · intro h; exact ⟨31, by omega, by omega, by omega⟩

/-- Under Fulu the bound is 376 seconds. -/
theorem guide_target_fulu (D : Nat) :
    (∃ i, i < slotsPerEpoch ∧ guideTarget .fulu D i = true) ↔ D ≤ 376000 := by
  obtain ⟨h1, h2, -, -, -, h6, -⟩ := numbers
  unfold guideTarget guideSign
  simp only [decide_eq_true_iff]
  rw [h1, h2, h6]
  constructor
  · rintro ⟨i, hi, a, _⟩; omega
  · intro h; exact ⟨31, by omega, by omega, by omega⟩

/-- The guide's vote earns the source flag only within 57 seconds (56 under Fulu). -/
theorem guide_source_needs_57s (f : Fork) (i D : Nat) (h : GuideSourceFlag f i D) :
    D ≤ 60000 - dueMs f := by
  obtain ⟨h1, h2, h3, h4, -, -, -⟩ := numbers
  have hd := due_bounds f
  obtain ⟨⟨⟨k, hk, hw⟩, -⟩, -⟩ := h
  unfold CarriedBy guideSign at hk
  rw [h1, h2, h3] at hk
  rw [h4] at hw
  omega

/-! ## The real distances -/

theorem ephemeris_days : oneWayMs.length = 1527 := by decide +kernel

/-- On every day Mars is at least 322.981 seconds away. -/
theorem every_day_at_least : ∀ D ∈ oneWayMs, 322981 ≤ D := by decide +kernel

/-- On no day can any vote from Mars earn the head flag, or the source and target flags together. -/
theorem never_head_never_both : ∀ D ∈ oneWayMs, ∀ (i : Nat) (sign : Int), i < slotsPerEpoch →
    ¬ HeadFlag i sign D ∧ ¬ (SourceFlag i sign D ∧ TargetFlag i sign D) := by
  intro D hD i sign hi
  have h := every_day_at_least D hD
  exact ⟨no_head_past_6s i sign D (by omega), not_both_past_216s i sign D hi (by omega)⟩

/-- On no day does a validator that follows the guide earn the source flag. -/
theorem guide_never_source : ∀ D ∈ oneWayMs, ∀ (f : Fork) (i : Nat), ¬ GuideSourceFlag f i D := by
  intro D hD f i hs
  have h := every_day_at_least D hD
  have := guide_source_needs_57s f i D hs
  omega

/-- The target flag is within reach of light on 123 of the 1,527 days. -/
theorem days_target_possible : oneWayMs.countP (fun D => decide (D ≤ 378000)) = 123 := by decide +kernel

/-- The source flag is on 161. -/
theorem days_source_possible : oneWayMs.countP (fun D => decide (D ≤ 408000)) = 161 := by decide +kernel

/-- A validator that follows the guide gets a target vote on 119, under the fork in force each day. -/
theorem days_guide_target :
    (oneWayMs.take fuluDays).countP (fun D => decide (D ≤ 376000)) +
    (oneWayMs.drop fuluDays).countP (fun D => decide (D ≤ 375000)) = 119 := by decide +kernel

/-- At these distances the guide earns the target flag in at most 5 of the 32 slots. -/
theorem guide_at_most_5_slots (f : Fork) (D : Nat) (hD : 322981 ≤ D) : guideTargetSlots f D ≤ 5 := by
  obtain ⟨h1, h2, -, -, -, -, -⟩ := numbers
  have hd := due_bounds f
  have key : ∀ i ∈ List.range slotsPerEpoch, guideTarget f D i = true → decide (27 ≤ i) = true := by
    intro i _ hv
    unfold guideTarget guideSign at hv
    rw [decide_eq_true_iff, h1, h2] at hv
    exact decide_eq_true (by omega)
  have mono := List.countP_mono_left key
  have five : (List.range slotsPerEpoch).countP (fun i => decide (27 ≤ i)) = 5 := by decide
  unfold guideTargetSlots
  omega

/-- So its penalties always exceed its rewards: over an epoch's slots it nets at most -1020 where a
perfect validator nets 1728, a loss of at least 59%. -/
theorem guide_always_loses (f : Fork) (D : Nat) (hD : 322981 ≤ D) :
    netWeight (guideTargetSlots f D) ≤ -1020 ∧
    slotsPerEpoch * (timelySourceWeight + timelyTargetWeight + timelyHeadWeight) = 1728 := by
  have h := guide_at_most_5_slots f D hD
  have hs : timelySourceWeight = 14 := by decide
  have ht : timelyTargetWeight = 26 := by decide
  have hn : slotsPerEpoch = 32 := by decide
  refine ⟨?_, by decide⟩
  unfold netWeight
  rw [hs, ht, hn]
  omega

/-- A validator that waits for the target and signs late does earn: 12 of 54 for each vote, 22%. -/
theorem waiting_nets : netWeight slotsPerEpoch = 384 := by decide

end MarsCheck
