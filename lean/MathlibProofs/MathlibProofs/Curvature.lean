module
public import MathlibProofs.FiniteCriterion

@[expose] public section

/-!
# Curvature of a difference of finite log partitions

Use the positive support of the base weights on each side. In the policy
model the prior statistic is J and the posterior statistic is J − γ K_c.
The fixed factor exp(−γ G) belongs in the posterior weights. The two
tilted laws can have different means even at zero coupling.
-/

open Set Filter Topology Real SupportMaxima
noncomputable section
namespace MathlibProofs.Curvature

variable {α β : Type*} (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
  (hw : ∀ i ∈ s, 0 < w i)

/-- The normalized second central moment of a score under its finite tilt. -/
def tiltedVariance (x : ℝ) : ℝ :=
  (∑ i ∈ s, w i * exp (x * f i) * (f i - mean s w f x) ^ 2) / partition s w f x

/-- At zero the weights are normalized only by their original total mass. -/
theorem tiltedVariance_at_zero :
    tiltedVariance s w f 0 =
      (∑ i ∈ s, w i * (f i - (∑ j ∈ s, w j * f j) / (∑ j ∈ s, w j)) ^ 2) /
        (∑ i ∈ s, w i) := by
  simp [tiltedVariance, mean, partition]

include hs hw

theorem tiltedVariance_nonneg (x : ℝ) : 0 ≤ tiltedVariance s w f x :=
  div_nonneg (Finset.sum_nonneg fun i hi =>
    mul_nonneg (mul_pos (hw i hi) (exp_pos _)).le (sq_nonneg _))
    (partition_pos s hs w f hw x).le

/-- Expanding the centered square gives the quotient-rule expression. -/
theorem tiltedVariance_eq_moments (x : ℝ) :
    tiltedVariance s w f x =
      partition s (w * f * f) f x / partition s w f x - (mean s w f x) ^ 2 := by
  have expand (m : ℝ) :
      (∑ i ∈ s, w i * exp (x * f i) * (f i - m) ^ 2) =
        partition s (w * f * f) f x - 2 * m * partition s (w * f) f x +
          m ^ 2 * partition s w f x := by
    simp only [partition, Pi.mul_apply, Finset.mul_sum, ← Finset.sum_sub_distrib,
      ← Finset.sum_add_distrib]
    apply Finset.sum_congr rfl
    intro i _
    ring
  rw [tiltedVariance, expand, mean]
  have h := (partition_pos s hs w f hw x).ne'
  field_simp
  ring

theorem hasDerivAt_mean (x : ℝ) :
    HasDerivAt (mean s w f) (tiltedVariance s w f x) x := by
  have h := (partition_pos s hs w f hw x).ne'
  rw [tiltedVariance_eq_moments s hs w f hw]
  convert (hasDerivAt_partition s (w * f) f x).div (hasDerivAt_partition s w f x) h using 1
  · rfl
  · unfold mean
    field_simp

/-- A single log partition has nonnegative curvature. -/
theorem logPartition_second_derivative (x : ℝ) :
    deriv (deriv (logPartition s w f)) x = tiltedVariance s w f x := by
  rw [deriv_eq (hasDerivAt_logPartition s hs w f hw)]
  exact (hasDerivAt_mean s hs w f hw x).deriv

variable (t : Finset β) (ht : t.Nonempty) (v g : β → ℝ) (hv : ∀ j ∈ t, 0 < v j)
include ht hv

local notation "F" => FiniteCriterion.energy s w f t v g
local notation "V₁" => tiltedVariance s w f
local notation "V₂" => tiltedVariance t v g

theorem hasDerivAt_energy_slope (x : ℝ) :
    HasDerivAt (deriv F) (V₁ x - V₂ x) x := by
  have hf : deriv F = fun y => mean s w f y - mean t v g y :=
    funext fun y => (hasDerivAt_logPartition_sub s hs w f hw t ht v g hv y).deriv
  rw [hf]
  exact (hasDerivAt_mean s hs w f hw x).sub (hasDerivAt_mean t ht v g hv x)

/-- The curvature is the prior variance minus the posterior variance. -/
theorem energy_second_derivative (x : ℝ) :
    deriv (deriv F) x = V₁ x - V₂ x :=
  (hasDerivAt_energy_slope s hs w f hw t ht v g hv x).deriv

/-- The comparison includes the endpoints whenever they belong to the interval.
A singleton is excluded since every function on it is convex. -/
theorem convexOn_iff_variance {D : Set ℝ} (hD : Convex ℝ D) (hsize : D.Nontrivial) :
    ConvexOn ℝ D F ↔ ∀ x ∈ D, V₂ x ≤ V₁ x := by
  have ha := FiniteCriterion.analytic_energy s hs w f hw t ht v g hv
  have df : Differentiable ℝ F := fun x => (ha x (mem_univ x)).differentiableAt
  have dd := hasDerivAt_energy_slope s hs w f hw t ht v g hv
  constructor
  · intro hc x hx
    have hm := hc.monotoneOn_deriv (fun y _ => df y)
    have hu := uniqueDiffOn_convex hD (hD.nontrivial_iff_nonempty_interior.mp hsize)
    apply sub_nonneg.mp
    rw [← (dd x).hasDerivWithinAt.derivWithin (hu x hx)]
    exact hm.derivWithin_nonneg
  · intro hvv
    have df' : Differentiable ℝ (deriv F) := fun x => (dd x).differentiableAt
    apply convexOn_of_deriv2_nonneg' hD df.differentiableOn df'.differentiableOn
    intro x hx
    change 0 ≤ deriv (deriv F) x
    rw [(dd x).deriv]
    exact sub_nonneg.mpr (hvv x hx)

/-- Strict comparison only on the interior suffices for strict convexity. -/
theorem strictConvexOn_of_variance {D : Set ℝ} (hD : Convex ℝ D)
    (h : ∀ x ∈ interior D, V₂ x < V₁ x) : StrictConvexOn ℝ D F := by
  have ha := FiniteCriterion.analytic_energy s hs w f hw t ht v g hv
  apply strictConvexOn_of_deriv2_pos hD ha.continuous.continuousOn
  intro x hx
  change 0 < deriv (deriv F) x
  rw [energy_second_derivative s hs w f hw t ht v g hv]
  exact sub_pos.mpr (h x hx)

/-- Strictly larger posterior variance at zero gives a nontrivial
right-hand interval of strict concavity. No sign on the slope is needed. -/
theorem strictConcaveOn_near_zero (h : V₁ 0 < V₂ 0) :
    ∃ ε : ℝ, 0 < ε ∧ StrictConcaveOn ℝ (Icc 0 ε) F := by
  have ha := FiniteCriterion.analytic_energy s hs w f hw t ht v g hv
  have h0 : deriv (deriv F) 0 < 0 := by
    rw [energy_second_derivative s hs w f hw t ht v g hv]
    exact sub_neg.mpr h
  have near : {x | deriv (deriv F) x < 0} ∈ 𝓝[≥] (0 : ℝ) :=
    nhdsWithin_le_nhds ((ha.deriv.deriv.continuous.tendsto 0) (gt_mem_nhds h0))
  obtain ⟨ε, hε, hneg⟩ := mem_nhdsGE_iff_exists_Icc_subset.mp near
  exact ⟨ε, hε, strictConcaveOn_of_deriv2_neg' (convex_Icc _ _) ha.continuous.continuousOn
    (fun _ hx => hneg hx)⟩

/-- Reversing the variance gap gives a nontrivial interval of strict convexity. -/
theorem strictConvexOn_near_zero (h : V₂ 0 < V₁ 0) :
    ∃ ε : ℝ, 0 < ε ∧ StrictConvexOn ℝ (Icc 0 ε) F := by
  have ha := FiniteCriterion.analytic_energy s hs w f hw t ht v g hv
  have h0 : 0 < deriv (deriv F) 0 := by
    rw [energy_second_derivative s hs w f hw t ht v g hv]
    exact sub_pos.mpr h
  have near : {x | 0 < deriv (deriv F) x} ∈ 𝓝[≥] (0 : ℝ) :=
    nhdsWithin_le_nhds ((ha.deriv.deriv.continuous.tendsto 0) (lt_mem_nhds h0))
  obtain ⟨ε, hε, hpos⟩ := mem_nhdsGE_iff_exists_Icc_subset.mp near
  exact ⟨ε, hε, strictConvexOn_of_deriv2_pos' (convex_Icc _ _) ha.continuous.continuousOn
    (fun _ hx => hpos hx)⟩

/-- A genuine quadratic Taylor polynomial with a uniform cubic remainder
on every finite nonnegative interval. Both coefficients are evaluated
under the correct zero-coupling laws. -/
theorem energy_taylor_bound {b : ℝ} (hb : 0 < b) :
    ∃ C : ℝ, 0 ≤ C ∧ ∀ x ∈ Icc 0 b,
      |F x - (F 0 + (mean s w f 0 - mean t v g 0) * x +
        (V₁ 0 - V₂ 0) / 2 * x ^ 2)| ≤ C * x ^ 3 := by
  have ha := FiniteCriterion.analytic_energy s hs w f hw t ht v g hv
  have hd (n : ℕ) : iteratedDerivWithin n F (Icc 0 b) 0 = (deriv^[n] F) 0 := by
    rw [iteratedDerivWithin_eq_iteratedDeriv (uniqueDiffOn_Icc hb) ha.contDiff.contDiffAt
      (left_mem_Icc.mpr hb.le), iteratedDeriv_eq_iterate]
  have h1 : (deriv^[1] F) 0 = mean s w f 0 - mean t v g 0 :=
    (hasDerivAt_logPartition_sub s hs w f hw t ht v g hv 0).deriv
  have h2 : (deriv^[2] F) 0 = V₁ 0 - V₂ 0 :=
    energy_second_derivative s hs w f hw t ht v g hv 0
  have poly (x : ℝ) : taylorWithinEval F 2 (Icc 0 b) 0 x =
      F 0 + (mean s w f 0 - mean t v g 0) * x + (V₁ 0 - V₂ 0) / 2 * x ^ 2 := by
    rw [taylorWithinEval_succ F 1, taylorWithinEval_succ F 0, taylor_within_zero_eval,
      hd 1, hd 2, h1, h2]
    norm_num [smul_eq_mul]
    ring
  obtain ⟨C, hC⟩ := exists_taylor_mean_remainder_bound (n := 2) (f := F) hb.le
    ha.contDiff.contDiffOn
  refine ⟨max C 0, le_max_right _ _, ?_⟩
  intro x hx
  have bound := hC x hx
  rw [Real.norm_eq_abs, sub_zero, poly] at bound
  exact bound.trans (mul_le_mul_of_nonneg_right (le_max_left _ _) (pow_nonneg hx.1 _))

/-- The same positive window supports both strict concavity and the
Taylor upper bound with its strictly negative quadratic coefficient. -/
theorem local_concavity_taylor (h : V₁ 0 < V₂ 0) :
    (V₁ 0 - V₂ 0) / 2 < 0 ∧
      ∃ ε C : ℝ, 0 < ε ∧ 0 ≤ C ∧ StrictConcaveOn ℝ (Icc 0 ε) F ∧
        ∀ x ∈ Icc 0 ε, F x ≤ F 0 + (mean s w f 0 - mean t v g 0) * x +
          (V₁ 0 - V₂ 0) / 2 * x ^ 2 + C * x ^ 3 := by
  obtain ⟨ε, hε, hc⟩ := strictConcaveOn_near_zero s hs w f hw t ht v g hv h
  obtain ⟨C, hC, bound⟩ := energy_taylor_bound s hs w f hw t ht v g hv hε
  refine ⟨div_neg_of_neg_of_pos (sub_neg.mpr h) (by norm_num), ε, C, hε, hC, hc, ?_⟩
  intro x hx
  exact sub_le_iff_le_add'.mp (abs_le.mp (bound x hx)).2

end MathlibProofs.Curvature
