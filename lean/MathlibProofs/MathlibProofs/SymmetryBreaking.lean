module
public import MathlibProofs.Calibration
public import MathlibProofs.Information

@[expose] public section

/-!
# Dependence can fall while the expected score increases

The lab's biased binary pair has one maximizing cell. At every finite
positive coupling its cross product differs from that of a product law.
As the tilt grows it concentrates at one cell, so the total correlation
returns to zero. This conclusion requires continuity at zero probabilities.
-/
noncomputable section
namespace MathlibProofs.SymmetryBreaking

open Filter Topology Real SupportMaxima Concentration Information
universe u
variable {A : Type u} [Fintype A] [DecidableEq A] {K : ℕ}

omit [DecidableEq A] in
theorem continuous_entropy : Continuous (entropy (A := A)) := by
  unfold entropy
  exact (continuous_finsetSum _ fun i _ => continuous_mul_log.comp (continuous_apply i)).neg

theorem continuous_tc : Continuous (totalCorrelation (A := A) (K := K)) := by
  unfold totalCorrelation
  refine Continuous.sub (continuous_finsetSum _ fun k _ => continuous_entropy.comp ?_) continuous_entropy
  apply continuous_pi
  intro a
  unfold streamMarginal
  refine continuous_finsetSum _ fun i _ => ?_
  by_cases h : i k = a
  · simp only [h, ite_true]
    exact continuous_apply i
  · simp only [h, ite_false]
    exact continuous_const

theorem point_tc (z : Fin K → A) :
    totalCorrelation (fun i => if i = z then 1 else 0) = 0 := by
  have marg (k : Fin K) (a : A) :
      streamMarginal (fun i => if i = z then 1 else 0) k a = if z k = a then 1 else 0 := by
    unfold streamMarginal
    rw [Finset.sum_eq_single_of_mem z (Finset.mem_univ _)]
    · simp
    · intro i _ hi
      simp [hi]
  have zero {B : Type u} [Fintype B] (p : B → ℝ) (h : ∀ i, p i = 0 ∨ p i = 1) :
      entropy p = 0 := by
    unfold entropy
    rw [Finset.sum_eq_zero, neg_zero]
    intro i _
    rcases h i with e | e <;> simp [e]
  unfold totalCorrelation
  rw [zero (fun i => if i = z then 1 else 0) (by intro i; split <;> simp), sub_zero]
  refine Finset.sum_eq_zero fun k _ => zero _ fun a => ?_
  rw [marg]
  split <;> simp

/-- Any finite positive tilt with a single maximizing joint policy loses
all dependence in the limit, regardless of the number of streams. -/
theorem limit_unique (w f : (Fin K → A) → ℝ) (hw : ∀ i, 0 < w i)
    (z : Fin K → A) (hz : ∀ i, i ≠ z → f i < f z) :
    Tendsto (fun x => totalCorrelation (posterior Finset.univ w f x)) atTop (𝓝 0) := by
  have hs : (Finset.univ : Finset (Fin K → A)).Nonempty := ⟨z, Finset.mem_univ _⟩
  have sup : Finset.univ.sup' hs f = f z := by
    apply le_antisymm _ (Finset.le_sup' f (Finset.mem_univ _))
    apply Finset.sup'_le
    intro i _
    by_cases h : i = z
    · exact le_of_eq (congrArg f h)
    · exact (hz i h).le
  have mass : topMass Finset.univ w f (f z) = w z := by
    unfold topMass
    rw [Finset.sum_eq_single_of_mem z (Finset.mem_univ _)]
    · simp
    · exact fun i _ hi => ite_eq_right (hz i hi).ne
  rw [← point_tc z]
  apply continuous_tc.continuousAt.tendsto.comp
  apply tendsto_pi_nhds.mpr
  intro i
  have h := posterior_limit Finset.univ hs w f (fun j _ => hw j) i (Finset.mem_univ _)
  rw [sup, limitingLaw, mass] at h
  by_cases hi : i = z
  · simpa [hi, (hw z).ne'] using h
  · simpa [hi, (hz i hi).ne] using h

/-- The exact score J − K_c of the lab's broken-symmetry preset. -/
def score (i : Fin 2 → Bool) : ℝ :=
  if i 0 = i 1 then (if i 0 then 1 / 5 else 1) else -1

def pair (x : ℝ) := posterior Finset.univ (fun _ => 1) score x

theorem pair_limit : Tendsto (fun x => totalCorrelation (pair x)) atTop (𝓝 0) := by
  refine limit_unique _ _ (fun _ => one_pos) (fun _ => false) ?_
  intro i hi
  have excl : ¬ (i 0 = false ∧ i 1 = false) := by
    intro h
    exact hi (by funext k; fin_cases k <;> simp [h.1, h.2])
  cases h : i 0 <;> cases j : i 1 <;> first | exact False.elim (excl ⟨h, j⟩) | norm_num [score, h, j]

theorem pair_dependent (x : ℝ) (hx : 0 < x) : pair x ≠ projection (pair x) := by
  intro he
  have cross : pair x ![false, false] * pair x ![true, true] =
      pair x ![false, true] * pair x ![true, false] := by
    rw [he]
    simp [projection, Fin.prod_univ_two]
    ring
  have hp := (partition_pos Finset.univ Finset.univ_nonempty (fun _ => 1) score
    (fun _ _ => one_pos) x).ne'
  simp [pair, posterior, score, div_mul_div_comm, ← exp_add] at cross
  have equal := exp_injective (div_left_inj' (mul_ne_zero hp hp) |>.mp cross)
  linarith

theorem pair_positive (x : ℝ) (hx : 0 < x) : 0 < totalCorrelation (pair x) := by
  have hp : ∀ i, 0 < pair x i := fun _ => div_pos (mul_pos one_pos (exp_pos _))
    (partition_pos _ Finset.univ_nonempty _ _ (fun _ _ => one_pos) _)
  have hn : ∑ i, pair x i = 1 :=
    posterior_unit _ Finset.univ_nonempty _ _ (fun _ _ => one_pos) _
  rw [entropy_gap _ hp]
  exact divergence_pos _ _ hp (proj_pos _ hp) hn (proj_unit _ hn) (pair_dependent x hx)

/-- A larger coupling with strictly less dependence exists after every
positive starting value. No grid search or floating arithmetic is needed. -/
theorem later_decrease (x : ℝ) (hx : 0 < x) :
    ∃ y > x, totalCorrelation (pair y) < totalCorrelation (pair x) :=
  ((eventually_gt_atTop x).and (pair_limit.eventually (gt_mem_nhds (pair_positive x hx)))).exists

/-- In this same model two natural response curves increase strictly on
the nonnegative ray, while dependence eventually decreases. -/
theorem contrasting_responses (x : ℝ) (hx : 0 < x) :
    ∃ y > x, totalCorrelation (pair y) < totalCorrelation (pair x) ∧
      mean Finset.univ (fun _ => 1) score x < mean Finset.univ (fun _ => 1) score y ∧
      Calibration.baselineKL Finset.univ (fun _ => 1) score x <
        Calibration.baselineKL Finset.univ (fun _ => 1) score y := by
  have hne : ∃ i ∈ Finset.univ, ∃ j ∈ Finset.univ, score i ≠ score j := by
    refine ⟨![false, false], Finset.mem_univ _, ![true, false], Finset.mem_univ _, ?_⟩
    norm_num [score]
  obtain ⟨y, hy, ht⟩ := later_decrease x hx
  refine ⟨y, hy, ht, ?_, ?_⟩
  · exact Calibration.strictMono_mean _ Finset.univ_nonempty _ _ (fun _ _ => one_pos) hne hy
  · exact Calibration.strictMonoOn_baselineKL _ Finset.univ_nonempty _ _ (fun _ _ => one_pos)
      hne hx.le (hx.trans hy).le hy

end MathlibProofs.SymmetryBreaking
