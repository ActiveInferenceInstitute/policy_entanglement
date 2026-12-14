module
public import Mathlib.Analysis.Calculus.Deriv.MeanValue

@[expose] public section

/-!
# A finite minimizer on the nonnegative half-line

D is the supplied derivative of f. For a nondecreasing D, the only flat
interval that could defeat uniqueness is a nontrivial interval of zeros.
The value of the limiting slope is a separate hypothesis.
-/

open Set Filter Topology

namespace PolicyStationarity

variable {D f : ℝ → ℝ} {d : ℝ}

/-- A nondecreasing function is bounded above by its finite limit at infinity. -/
theorem slope_le_limit (hm : MonotoneOn D (Ici 0)) (hd : Tendsto D atTop (𝓝 d))
    {x : ℝ} (hx : 0 ≤ x) : D x ≤ d := by
  apply ge_of_tendsto hd
  exact (eventually_ge_atTop x).mono fun _ hxy => hm hx (hx.trans hxy) hxy

/-- Two distinct zeros of a nondecreasing slope force an entire zero interval. -/
theorem no_zero_interval_iff (hm : MonotoneOn D (Ici 0)) :
    (∀ a b : ℝ, 0 ≤ a → a < b → ¬ ∀ t ∈ Icc a b, D t = 0) ↔
      Set.Subsingleton {x : ℝ | 0 ≤ x ∧ D x = 0} := by
  constructor
  · intro h
    have ordered : ∀ a b : ℝ, 0 ≤ a → D a = 0 → D b = 0 → ¬ a < b := by
      intro a b ha da db hab
      apply h a b ha hab
      intro t ht
      have ht0 := ha.trans ht.1
      exact le_antisymm ((hm ht0 (ha.trans hab.le) ht.2).trans db.le)
        (da.ge.trans (hm ha ht0 ht.1))
    intro x hx y hy
    exact le_antisymm (not_lt.mp (ordered y x hy.1 hy.2 hx.2))
      (not_lt.mp (ordered x y hx.1 hx.2 hy.2))
  · intro hz a b ha hab h
    exact hab.ne (hz (x := a) (y := b) ⟨ha, h a (left_mem_Icc.mpr hab.le)⟩
      ⟨ha.trans hab.le, h b (right_mem_Icc.mpr hab.le)⟩)

/-- A nonpositive limiting slope excludes any stationary point, including zero. -/
theorem no_stationary_of_nonpos (hm : MonotoneOn D (Ici 0))
    (hz : Set.Subsingleton {x : ℝ | 0 ≤ x ∧ D x = 0})
    (hd : Tendsto D atTop (𝓝 d)) (hd0 : d ≤ 0)
    {x : ℝ} (hx : 0 ≤ x) : D x ≠ 0 := by
  intro dx
  have hxy : x < x + 1 := lt_add_one x
  have hy := hx.trans hxy.le
  have dy : D (x + 1) = 0 := le_antisymm
    ((slope_le_limit hm hd hy).trans hd0) (dx.ge.trans (hm hx hy hxy.le))
  exact hxy.ne (hz ⟨hx, dx⟩ ⟨hy, dy⟩)

/-- In particular a limit of exactly zero can leave the objective strictly decreasing. -/
theorem strictAnti_of_nonpos (hf : ∀ x : ℝ, 0 ≤ x → HasDerivAt f (D x) x)
    (hm : MonotoneOn D (Ici 0))
    (hz : Set.Subsingleton {x : ℝ | 0 ≤ x ∧ D x = 0})
    (hd : Tendsto D atTop (𝓝 d)) (hd0 : d ≤ 0) : StrictAntiOn f (Ici 0) := by
  apply strictAntiOn_of_deriv_neg (convex_Ici 0)
  · exact fun x hx => (hf x hx).continuousAt.continuousWithinAt
  · intro x hx
    have hx0 : 0 ≤ x := interior_subset hx
    rw [(hf x hx0).deriv]
    exact lt_of_le_of_ne ((slope_le_limit hm hd hx0).trans hd0)
      (no_stationary_of_nonpos hm hz hd hd0 hx0)

/-- Every proposed finite minimizer is beaten by the point one unit to its right. -/
theorem no_minimum_of_nonpos (hf : ∀ x : ℝ, 0 ≤ x → HasDerivAt f (D x) x)
    (hm : MonotoneOn D (Ici 0))
    (hz : Set.Subsingleton {x : ℝ | 0 ≤ x ∧ D x = 0})
    (hd : Tendsto D atTop (𝓝 d)) (hd0 : d ≤ 0)
    {x : ℝ} (hx : 0 ≤ x) : ¬ IsMinOn f (Ici 0) x := by
  intro h
  have hxy : x < x + 1 := lt_add_one x
  have hy := hx.trans hxy.le
  exact (strictAnti_of_nonpos hf hm hz hd hd0 hx hy hxy).not_ge
    (isMinOn_iff.mp h (x + 1) hy)

/-- A negative initial slope and a positive limiting slope give a finite interior zero. -/
theorem positive_zero (hc : ContinuousOn D (Ici 0)) (h0 : D 0 < 0)
    (hd : Tendsto D atTop (𝓝 d)) (hd0 : 0 < d) :
    ∃ x : ℝ, 0 < x ∧ D x = 0 := by
  obtain ⟨b, hb, db⟩ := ((eventually_gt_atTop (0 : ℝ)).and
    (hd.eventually_const_lt hd0)).exists
  obtain ⟨x, hx, dx⟩ := intermediate_value_Ioo hb.le
    (hc.mono Icc_subset_Ici_self) (show (0 : ℝ) ∈ Ioo (D 0) (D b) from ⟨h0, db⟩)
  exact ⟨x, hx.1, dx⟩

/-- A zero of a nondecreasing slope with no zero plateau is a strict global minimum. -/
theorem strict_minimum_at_zero_of_derivative
    (hf : ∀ x : ℝ, 0 ≤ x → HasDerivAt f (D x) x)
    (hm : MonotoneOn D (Ici 0))
    (hz : Set.Subsingleton {x : ℝ | 0 ≤ x ∧ D x = 0})
    {x : ℝ} (hx : 0 ≤ x) (dx : D x = 0) {y : ℝ} (hy : 0 ≤ y) (hne : y ≠ x) :
    f x < f y := by
  rcases lt_or_gt_of_ne hne with h | h
  · have fall : StrictAntiOn f (Icc 0 x) := by
      apply strictAntiOn_of_deriv_neg (convex_Icc 0 x)
      · exact fun t ht => (hf t ht.1).continuousAt.continuousWithinAt
      · intro t ht
        rw [interior_Icc] at ht
        rw [(hf t ht.1.le).deriv]
        exact lt_of_le_of_ne ((hm ht.1.le hx ht.2.le).trans dx.le) fun dt =>
          ht.2.ne (hz ⟨ht.1.le, dt⟩ ⟨hx, dx⟩)
    exact fall ⟨hy, h.le⟩ ⟨hx, le_rfl⟩ h
  · have rise : StrictMonoOn f (Ici x) := by
      apply strictMonoOn_of_deriv_pos (convex_Ici x)
      · exact fun t ht => (hf t (hx.trans ht)).continuousAt.continuousWithinAt
      · intro t ht
        rw [interior_Ici] at ht
        have hxt : x < t := ht
        have ht0 := hx.trans hxt.le
        rw [(hf t ht0).deriv]
        exact lt_of_le_of_ne (dx.ge.trans (hm hx ht0 hxt.le)) fun dt =>
          hxt.ne (hz ⟨hx, dx⟩ ⟨ht0, dt.symm⟩)
    exact rise (le_refl x) h.le h

/-- Finite attainment with a nondecreasing slope. Only the zero level must be unique. -/
theorem unique_positive_minimizer_iff
    (hf : ∀ x : ℝ, 0 ≤ x → HasDerivAt f (D x) x)
    (hc : ContinuousOn D (Ici 0)) (hm : MonotoneOn D (Ici 0))
    (hz : Set.Subsingleton {x : ℝ | 0 ≤ x ∧ D x = 0})
    (h0 : D 0 < 0) (hd : Tendsto D atTop (𝓝 d)) :
    (∃! x : ℝ, 0 < x ∧ IsMinOn f (Ici 0) x) ↔ 0 < d := by
  constructor
  · rintro ⟨x, ⟨hx, hmin⟩, _⟩
    exact lt_of_not_ge fun h => no_minimum_of_nonpos hf hm hz hd h hx.le hmin
  · intro h
    obtain ⟨x, hx, dx⟩ := positive_zero hc h0 hd h
    refine ⟨x, ⟨hx, isMinOn_iff.mpr ?_⟩, ?_⟩
    · intro y hy
      by_cases heq : y = x
      · exact le_of_eq (congrArg f heq.symm)
      · exact (strict_minimum_at_zero_of_derivative hf hm hz hx.le dx hy heq).le
    · rintro y ⟨hy, hmin⟩
      by_contra hne
      exact (strict_minimum_at_zero_of_derivative hf hm hz hx.le dx hy.le hne).not_ge
        (isMinOn_iff.mp hmin x hx.le)

/-- Strict growth of the derivative supplies the zero-level uniqueness hypothesis. -/
theorem strictMono_criterion
    (hf : ∀ x : ℝ, 0 ≤ x → HasDerivAt f (D x) x)
    (hc : ContinuousOn D (Ici 0)) (hm : StrictMonoOn D (Ici 0))
    (h0 : D 0 < 0) (hd : Tendsto D atTop (𝓝 d)) :
    (∃! x : ℝ, 0 < x ∧ IsMinOn f (Ici 0) x) ↔ 0 < d := by
  refine unique_positive_minimizer_iff hf hc hm.monotoneOn ?_ h0 hd
  intro x hx y hy
  exact hm.injOn hx.1 hy.1 (hx.2.trans hy.2.symm)

end PolicyStationarity
