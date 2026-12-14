module
public import MathlibProofs.SupportMaxima
public import MathlibProofs.Stationarity
public import MathlibProofs.TailCriterion
public import MathlibProofs.TopMass

@[expose] public section

/-!
# Attainment for a difference of finite log partitions

The first sum can be the coupled prior and the second the posterior
normalizer, with fixed costs absorbed into its weights. Take the positive
support of each law before forming its maximum. Ties keep their full mass.
-/

open Set Filter Topology SupportMaxima
noncomputable section
namespace MathlibProofs.FiniteCriterion

/-- For a continuous function with finite limit L on a closed ray,
a single value at or below L characterizes attainment on that ray. -/
theorem attained_iff_le_limit {F : ℝ → ℝ} {L : ℝ} (hc : Continuous F)
    (hl : Tendsto F atTop (𝓝 L)) :
    (∃ x : ℝ, 0 ≤ x ∧ IsMinOn F (Ici 0) x) ↔ ∃ x : ℝ, 0 ≤ x ∧ F x ≤ L := by
  constructor
  · rintro ⟨x, hx, hmin⟩
    exact ⟨x, hx, ge_of_tendsto hl ((eventually_ge_atTop 0).mono
      (fun y hy => isMinOn_iff.mp hmin y hy))⟩
  · rintro ⟨x, hx, hxL⟩
    by_cases below : ∃ y : ℝ, 0 ≤ y ∧ F y < L
    · obtain ⟨y, hy, hyL⟩ := below
      obtain ⟨b, hb⟩ := eventually_atTop.1 (hl.eventually (lt_mem_nhds hyL))
      let B := max b y
      have hyB : y ≤ B := le_max_right _ _
      obtain ⟨z, hz, hm⟩ := isCompact_Icc.exists_isMinOn
        (nonempty_Icc.mpr (hy.trans hyB)) hc.continuousOn
      refine ⟨z, hz.1, isMinOn_iff.mpr ?_⟩
      intro r hr
      rcases le_total r B with h | h
      · exact isMinOn_iff.mp hm r ⟨hr, h⟩
      · exact (isMinOn_iff.mp hm y ⟨hy, hyB⟩).trans
          (hb r ((le_max_left b y).trans h)).le
    · exact ⟨x, hx, isMinOn_iff.mpr fun y hy =>
        hxL.trans (le_of_not_gt fun h => below ⟨y, hy, h⟩)⟩

variable {α β : Type*} (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i) (t : Finset β) (ht : t.Nonempty)
    (v g : β → ℝ) (hv : ∀ i ∈ t, 0 < v i)

/-- The finite log-partition objective. No shared state space is required. -/
def energy (x : ℝ) := logPartition s w f x - logPartition t v g x

local notation "F" => energy s w f t v g

include hs hw ht hv

theorem analytic_energy : AnalyticOnNhd ℝ F univ :=
  (TailCriterion.analytic_log_sum s hs w f hw).sub
    (TailCriterion.analytic_log_sum t ht v g hv)

/-- Sufficient even for objectives that are nonconvex. -/
theorem attained_of_max_gap (h0 : deriv F 0 < 0)
    (hgap : t.sup' ht g < s.sup' hs f) :
    ∃ x : ℝ, 0 < x ∧ IsMinOn F (Ici 0) x := by
  have ha := analytic_energy s hs w f hw t ht v g hv
  exact TailCriterion.positive_attainment
    (fun x => (ha x (mem_univ x)).differentiableAt) h0
    (tendsto_deriv_logPartition_sub s hs w f hw t ht v g hv) (sub_pos.mpr hgap)

/-- Under convexity, the gap is also necessary. In the positive case the
minimizer is unique. No strict convexity hypothesis is required. -/
theorem unique_iff_max_gap (hc : ConvexOn ℝ (Ici 0) F) (h0 : deriv F 0 < 0) :
    (∃! x : ℝ, 0 < x ∧ IsMinOn F (Ici 0) x) ↔ t.sup' ht g < s.sup' hs f := by
  have ha := analytic_energy s hs w f hw t ht v g hv
  have df : Differentiable ℝ F := fun x => (ha x (mem_univ x)).differentiableAt
  exact (PolicyStationarity.unique_positive_minimizer_iff
    (fun x _ => (df x).hasDerivAt) ha.deriv.continuous.continuousOn
    (hc.monotoneOn_deriv fun x _ => df x) (TailCriterion.no_plateau ha hc h0) h0
    (tendsto_deriv_logPartition_sub s hs w f hw t ht v g hv)).trans sub_pos

/-- A nonpositive gap rules out even a boundary minimizer under these assumptions. -/
theorem no_minimum_of_max_le (hc : ConvexOn ℝ (Ici 0) F) (h0 : deriv F 0 < 0)
    (hgap : s.sup' hs f ≤ t.sup' ht g) {x : ℝ} (hx : 0 ≤ x) :
    ¬ IsMinOn F (Ici 0) x := by
  have ha := analytic_energy s hs w f hw t ht v g hv
  have df : Differentiable ℝ F := fun y => (ha y (mem_univ y)).differentiableAt
  exact PolicyStationarity.no_minimum_of_nonpos
    (fun y _ => (df y).hasDerivAt) (hc.monotoneOn_deriv fun y _ => df y)
    (TailCriterion.no_plateau ha hc h0)
    (tendsto_deriv_logPartition_sub s hs w f hw t ht v g hv) (sub_nonpos.mpr hgap) hx

/-- With equal maxima the limit retains all tied maximizers. This test
does not require convexity or an initial slope condition. -/
theorem equal_maxima_criterion (he : s.sup' hs f = t.sup' ht g) :
    (∃ x : ℝ, 0 ≤ x ∧ IsMinOn F (Ici 0) x) ↔
      ∃ x : ℝ, 0 ≤ x ∧ F x ≤
        Real.log (topMass s w f (s.sup' hs f) / topMass t v g (t.sup' ht g)) :=
  attained_iff_le_limit (analytic_energy s hs w f hw t ht v g hv).continuous
    (PolicyTopMass.equal_maxima_limit s hs w f hw t ht v g hv he)

end MathlibProofs.FiniteCriterion
