module
public import Mathlib

@[expose] public section

/-! Existence on an unbounded coupling ray, without assuming convexity.
The second result explains why an analytic convex objective with negative
initial slope can have at most one zero of its derivative. -/

open Set Filter Topology
noncomputable section
namespace TailCriterion

theorem improve_from_zero {f : ℝ → ℝ} (hf : DifferentiableAt ℝ f 0)
    (h0 : deriv f 0 < 0) : ∃ y : ℝ, 0 < y ∧ f y < f 0 := by
  have hs : Tendsto (slope f 0) (𝓝[>] (0 : ℝ)) (𝓝 (deriv f 0)) :=
    hf.hasDerivAt.tendsto_slope.mono_left
      (nhdsWithin_mono _ fun _ hz => ne_of_gt hz)
  obtain ⟨y, hy, hy'⟩ := ((show ∀ᶠ y : ℝ in 𝓝[>] (0 : ℝ), 0 < y from self_mem_nhdsWithin).and
    (hs.eventually (gt_mem_nhds h0))).exists
  rw [slope_def_field, sub_zero] at hy'
  have pos : 0 < y := hy
  exact ⟨y, pos, sub_neg.mp (by simpa using (div_lt_iff₀ pos).mp hy')⟩

/-- A positive limiting derivative controls the tail even without convexity.
The compact interval may contain several minimizers. -/
theorem positive_attainment {f : ℝ → ℝ} {d : ℝ}
    (hf : Differentiable ℝ f) (h0 : deriv f 0 < 0)
    (hd : Tendsto (deriv f) atTop (𝓝 d)) (hp : 0 < d) :
    ∃ x : ℝ, 0 < x ∧ IsMinOn f (Ici 0) x := by
  obtain ⟨y, hy, hfy⟩ := improve_from_zero (hf 0) h0
  obtain ⟨b, hb⟩ := eventually_atTop.1 (hd.eventually (lt_mem_nhds hp))
  let B := max b y
  have hyB : y ≤ B := le_max_right _ _
  have hB : 0 ≤ B := hy.le.trans hyB
  have tail : MonotoneOn f (Ici B) := by
    apply monotoneOn_of_deriv_nonneg (convex_Ici _) hf.continuous.continuousOn hf.differentiableOn
    intro z hz
    have hz' : B ≤ z := interior_subset hz
    exact (hb z ((le_max_left b y).trans hz')).le
  obtain ⟨x, hx, hmin⟩ := isCompact_Icc.exists_isMinOn (nonempty_Icc.mpr hB)
    (hf.continuous.continuousOn)
  refine ⟨x, lt_of_le_of_ne hx.1 ?_, isMinOn_iff.mpr ?_⟩
  · rintro rfl
    exact (not_le.mpr hfy) (isMinOn_iff.mp hmin y ⟨hy.le, hyB⟩)
  · intro z hz
    rcases le_total z B with h | h
    · exact isMinOn_iff.mp hmin z ⟨hz, h⟩
    · exact (isMinOn_iff.mp hmin B ⟨hB, le_rfl⟩).trans (tail (mem_Ici.mpr le_rfl) (mem_Ici.mpr h) h)

/-- A monotone derivative with two zeros vanishes in a neighborhood.
Analytic continuation would then contradict the strict initial decrease. -/
theorem no_plateau {f : ℝ → ℝ} (ha : AnalyticOnNhd ℝ f univ)
    (hc : ConvexOn ℝ (Ici 0) f) (h0 : deriv f 0 < 0) :
    Set.Subsingleton {x : ℝ | 0 ≤ x ∧ deriv f x = 0} := by
  have hm := hc.monotoneOn_deriv fun x _ => (ha x (mem_univ x)).differentiableAt
  have impossible : ∀ x y : ℝ, 0 ≤ x → deriv f x = 0 → deriv f y = 0 → x < y → False := by
    intro x y hx hfx hfy hxy
    obtain ⟨z, hxz, hzy⟩ := exists_between hxy
    have he : deriv f =ᶠ[𝓝 z] (fun _ => (0:ℝ)) := by
      filter_upwards [Ioo_mem_nhds hxz hzy] with u hu
      have hu' : u ∈ Ici (0:ℝ) := hx.trans hu.1.le
      exact le_antisymm ((hm hu' (hx.trans hxy.le) hu.2.le).trans_eq hfy)
        (hfx.symm.trans_le (hm hx hu' hu.1.le))
    have hall := ha.deriv.eq_of_eventuallyEq analyticOnNhd_const he
    exact h0.ne (congrFun hall 0)
  intro x hx y hy
  rcases lt_trichotomy x y with h | h | h
  · exact (impossible x y hx.1 hx.2 hy.2 h).elim
  · exact h
  · exact (impossible y x hy.1 hy.2 hx.2 h).elim

theorem analytic_log_sum {α : Type*} (s : Finset α) (hs : s.Nonempty)
    (w g : α → ℝ) (hw : ∀ i ∈ s, 0 < w i) :
    AnalyticOnNhd ℝ (fun x : ℝ => Real.log (∑ i ∈ s, w i * Real.exp (x * g i))) univ := by
  intro x _
  apply AnalyticAt.log
  · apply Finset.analyticAt_fun_sum
    intro i _
    exact analyticAt_const.mul ((analyticAt_id.mul analyticAt_const).rexp')
  · exact Finset.sum_pos (fun i hi => mul_pos (hw i hi) (Real.exp_pos _)) hs

end TailCriterion
