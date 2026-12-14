module
public import MathlibProofs.SupportMaxima

@[expose] public section

/- Sharp remainder for the log-partition difference. The two finite sets
   can have different index types and tied maximizing scores. The constants
   are sums of every maximizing weight. -/
noncomputable section
namespace PolicyTopMass

open Real Filter Topology SupportMaxima

variable {α β : Type*}

/-- Subtracting the leading linear term leaves the log of the total
    maximizing weight, even if several indices attain the top score. -/
theorem centered_limit (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i) :
    Tendsto (fun x => logPartition s w f x - x * s.sup' hs f) atTop
      (𝓝 (log (topMass s w f (s.sup' hs f)))) := by
  have h := (tendsto_scaled_partition s hs w f).log (topMass_pos s hs w f hw).ne'
  refine h.congr' (Filter.Eventually.of_forall fun x => ?_)
  rw [log_mul (partition_pos s hs w f hw x).ne' (exp_pos _).ne', log_exp,
    mul_neg, ← sub_eq_add_neg]
  rfl

/-- The log ratio is its linear trend plus an intercept plus a vanishing
    remainder. No convexity or uniqueness of maximizing cells is needed. -/
theorem ratio_remainder (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i)
    (t : Finset β) (ht : t.Nonempty) (v g : β → ℝ) (hv : ∀ i ∈ t, 0 < v i) :
    Tendsto (fun x => logPartition s w f x - logPartition t v g x -
        x * (s.sup' hs f - t.sup' ht g)) atTop
      (𝓝 (log (topMass s w f (s.sup' hs f) / topMass t v g (t.sup' ht g)))) := by
  rw [log_div (topMass_pos s hs w f hw).ne' (topMass_pos t ht v g hv).ne']
  have h := (centered_limit s hs w f hw).sub (centered_limit t ht v g hv)
  refine h.congr' (Filter.Eventually.of_forall fun x => ?_)
  ring

/-- For equal maxima, the finite limit is the log ratio of the total
    weights of the maximizing sets. Attainment requires separate evidence. -/
theorem equal_maxima_limit (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i)
    (t : Finset β) (ht : t.Nonempty) (v g : β → ℝ) (hv : ∀ i ∈ t, 0 < v i)
    (h : s.sup' hs f = t.sup' ht g) :
    Tendsto (fun x => logPartition s w f x - logPartition t v g x) atTop
      (𝓝 (log (topMass s w f (s.sup' hs f) / topMass t v g (t.sup' ht g)))) := by
  simpa only [h, sub_self, mul_zero, sub_zero] using
    ratio_remainder s hs w f hw t ht v g hv

/-- A positive difference of maxima forces divergence to positive infinity. -/
theorem gap_positive (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i)
    (t : Finset β) (ht : t.Nonempty) (v g : β → ℝ) (hv : ∀ i ∈ t, 0 < v i)
    (h : t.sup' ht g < s.sup' hs f) :
    Tendsto (fun x => logPartition s w f x - logPartition t v g x) atTop atTop := by
  have grow : Tendsto (fun x : ℝ => x * (s.sup' hs f - t.sup' ht g)) atTop atTop :=
    tendsto_id.atTop_mul_const (sub_pos.mpr h)
  have r := ratio_remainder s hs w f hw t ht v g hv
  have hlim := r.add_atTop grow
  refine hlim.congr' (Filter.Eventually.of_forall fun x => ?_)
  simp only [sub_add_cancel]

/-- A negative gap makes the objective unbounded below. -/
theorem gap_negative (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i)
    (t : Finset β) (ht : t.Nonempty) (v g : β → ℝ) (hv : ∀ i ∈ t, 0 < v i)
    (h : s.sup' hs f < t.sup' ht g) :
    Tendsto (fun x => logPartition s w f x - logPartition t v g x) atTop atBot := by
  have hlim := tendsto_neg_atTop_atBot.comp (gap_positive t ht v g hv s hs w f hw h)
  simpa only [Function.comp_def, neg_sub] using hlim


end PolicyTopMass
