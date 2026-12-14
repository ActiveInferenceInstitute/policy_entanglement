module
public import Mathlib

@[expose] public section

/- Two independent uniform binary policy priors. Both streams deterministically
   predict their selected outcome, preferred with probabilities (2/3, 1/3).
   Thus exp(-G) is (2/3, 1/3). With J=±1/2, K_c=0, gamma=1, multiply both
   partition sums by the common factor 4 exp(x/2), leaving the ratio unchanged.
   The four cells, in order, are 00, 01, 10, 11. -/
noncomputable section
namespace MathlibProofs.PolicyOptimumAudit
open Real

def priorSum (x : ℝ) := exp x + 1 + 1 + exp x
def posteriorSum (x : ℝ) :=
  exp x * ((2:ℝ)/3) * (2/3) + 1 * (2/3) * (1/3) +
  1 * (1/3) * (2/3) + exp x * (1/3) * (1/3)

def F (x : ℝ) := log (18 * (1+exp x)) - log (5*exp x+4)
def slope (x : ℝ) := -exp x / ((1+exp x)*(5*exp x+4))

theorem partition_identity (x : ℝ) : log (priorSum x) - log (posteriorSum x) = F x := by
  have h₁ : 0 < priorSum x := by unfold priorSum; positivity
  have h₂ : 0 < posteriorSum x := by unfold posteriorSum; positivity
  unfold F
  rw [← log_div h₁.ne' h₂.ne', ← log_div (by positivity) (by positivity)]
  congr 1
  rw [div_eq_div_iff h₂.ne' (by positivity)]
  unfold priorSum posteriorSum
  ring

theorem exact_derivative (x : ℝ) : HasDerivAt F (slope x) x := by
  have e := Real.hasDerivAt_exp x
  have h₁ : HasDerivAt (fun z => 18 * (1+exp z)) (18 * exp x) x :=
    (e.const_add 1).const_mul 18
  have h₂ : HasDerivAt (fun z => 5 * exp z + 4) (5 * exp x) x :=
    (e.const_mul 5).add_const 4
  have h := (h₁.log (by dsimp; positivity)).sub (h₂.log (by dsimp; positivity))
  unfold F slope
  convert h using 1
  field_simp
  ring

theorem initially_decreasing : deriv F 0 = -(1/18 : ℝ) := by
  rw [(exact_derivative 0).deriv]
  norm_num [slope]

theorem no_stationary_point (x : ℝ) : deriv F x < 0 := by
  rw [(exact_derivative x).deriv]
  unfold slope
  exact div_neg_of_neg_of_pos (neg_neg_of_pos (exp_pos _)) (by positivity)

theorem strictly_decreasing : StrictAnti F := by
  apply strictAnti_of_deriv_neg
  · exact no_stationary_point

theorem no_finite_minimizer : ¬ ∃ x : ℝ, 0 ≤ x ∧ ∀ y : ℝ, 0 ≤ y → F x ≤ F y := by
  rintro ⟨x,hx,h⟩
  exact (not_lt_of_ge (h (x+1) (by linarith))) (strictly_decreasing (by linarith))

theorem strict_convexity : StrictConvexOn ℝ (Set.Ici 0) F := by
  apply StrictMonoOn.strictConvexOn_of_deriv (convex_Ici _)
  · exact (show Continuous F from continuous_iff_continuousAt.mpr
      fun x => (exact_derivative x).continuousAt).continuousOn
  intro x hx y hy hxy
  have hx0 : 0 ≤ x := interior_subset hx
  have hy0 : 0 ≤ y := interior_subset hy
  have he : exp x < exp y := exp_lt_exp.mpr hxy
  have hxy1 : 1 ≤ exp x * exp y := one_le_mul_of_one_le_of_one_le
    (Real.one_le_exp hx0) (Real.one_le_exp hy0)
  rw [(exact_derivative x).deriv, (exact_derivative y).deriv]
  unfold slope
  rw [div_lt_div_iff₀ (by positivity) (by positivity)]
  nlinarith [mul_pos (sub_pos.mpr he) (show 0 < 5*exp x*exp y-4 by linarith)]

theorem lower_bound (x : ℝ) : log (18/5) < F x := by
  unfold F
  rw [← log_div (by positivity) (by positivity)]
  apply Real.log_lt_log (by positivity)
  rw [lt_div_iff₀ (by positivity)]
  linarith

open Filter Topology

theorem limiting_value : Tendsto F atTop (𝓝 (log (18/5))) := by
  have e : Tendsto (fun x : ℝ => exp (-x)) atTop (𝓝 0) :=
    Real.tendsto_exp_atBot.comp tendsto_neg_atTop_atBot
  have h : Tendsto (fun x : ℝ => 18*(1+exp (-x))/(5+4*exp (-x))) atTop (𝓝 (18/5)) := by
    simpa [Pi.div_def] using (tendsto_const_nhds (x := (18:ℝ)) |>.mul
      ((tendsto_const_nhds (x := (1:ℝ))).add e)).div
        ((tendsto_const_nhds (x := (5:ℝ))).add
          ((tendsto_const_nhds (x := (4:ℝ))).mul e)) (by norm_num)
  have hf : F = fun x : ℝ => log (18*(1+exp (-x))/(5+4*exp (-x))) := by
    funext x
    unfold F
    rw [← log_div (by positivity) (by positivity), Real.exp_neg]
    congr 1
    field_simp
    ring
  rw [hf]
  exact h.log (by norm_num)

end MathlibProofs.PolicyOptimumAudit
