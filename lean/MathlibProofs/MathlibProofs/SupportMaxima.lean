module
public import Mathlib

@[expose] public section

/- Finite exponential tilts with explicit positive support.
   No equality of the two index types, supports or weights is assumed. -/
noncomputable section
namespace SupportMaxima

open Filter Topology Real

variable {α β : Type*}

/-- The finite exponential sum. Only indices in s contribute. -/
def partition (s : Finset α) (w f : α → ℝ) (x : ℝ) : ℝ :=
  ∑ i ∈ s, w i * exp (x * f i)

def logPartition (s : Finset α) (w f : α → ℝ) (x : ℝ) : ℝ :=
  log (partition s w f x)

/-- The normalized expectation of the score under the tilted weights. -/
def mean (s : Finset α) (w f : α → ℝ) (x : ℝ) : ℝ :=
  partition s (w * f) f x / partition s w f x

/-- Retain all maximizing indices, even if there are ties. -/
def topMass (s : Finset α) (w f : α → ℝ) (m : ℝ) : ℝ :=
  ∑ i ∈ s, if f i = m then w i else 0

theorem partition_pos (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i) (x : ℝ) : 0 < partition s w f x :=
  Finset.sum_pos (fun i hi => mul_pos (hw i hi) (exp_pos _)) hs

/-- The summed derivative is valid for signed coefficients as well. -/
theorem hasDerivAt_partition (s : Finset α) (w f : α → ℝ) (x : ℝ) :
    HasDerivAt (partition s w f) (partition s (w * f) f x) x := by
  unfold partition
  apply HasDerivAt.fun_sum (A := fun i y => w i * exp (y * f i))
  intro i _
  convert (((hasDerivAt_id' x).mul_const (f i)).exp.const_mul (w i)) using 1
  simp only [Pi.mul_apply]
  ring

/-- The log partition has derivative equal to the tilted expectation. -/
theorem hasDerivAt_logPartition (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i) (x : ℝ) :
    HasDerivAt (logPartition s w f) (mean s w f x) x :=
  (hasDerivAt_partition s w f x).log (partition_pos s hs w f hw x).ne'

theorem topMass_pos (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i) : 0 < topMass s w f (s.sup' hs f) := by
  obtain ⟨i, hi, hmax⟩ := Finset.exists_mem_eq_sup' hs f
  apply Finset.sum_pos'
  · intro j hj
    split
    · exact (hw j hj).le
    · exact le_rfl
  · exact ⟨i, hi, by simp [hmax, hw i hi]⟩

/-- Exponential rescaling leaves precisely the total weight on the top level.
This also works for signed coefficients, so it applies to the numerator of the mean. -/
theorem tendsto_scaled_partition (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ) :
    Tendsto (fun x => partition s w f x * exp (x * -(s.sup' hs f))) atTop
      (𝓝 (topMass s w f (s.sup' hs f))) := by
  let m := s.sup' hs f
  have scale (x : ℝ) :
      partition s w f x * exp (x * -m) = ∑ i ∈ s, w i * exp (x * (f i - m)) := by
    simp only [partition, Finset.sum_mul, mul_assoc, ← exp_add, ← mul_add, sub_eq_add_neg]
  change Tendsto (fun x => partition s w f x * exp (x * -m)) atTop (𝓝 (topMass s w f m))
  simp only [scale, topMass]
  apply tendsto_finsetSum s (f := fun i x => w i * exp (x * (f i - m)))
  intro i hi
  by_cases h : f i = m
  · simp only [h, sub_self, mul_zero, exp_zero, mul_one, ite_true]
    exact tendsto_const_nhds
  · have hl : f i < m := lt_of_le_of_ne (Finset.le_sup' f hi) h
    have neg : f i - m < 0 := sub_neg.mpr hl
    have decay : Tendsto (fun x : ℝ => exp (x * (f i - m))) atTop (𝓝 0) :=
      tendsto_exp_atBot.comp (tendsto_id.atTop_mul_const_of_neg neg)
    simpa [h] using decay.const_mul (w i)

/-- A finite tilted expectation tends to the largest score in its support. -/
theorem tendsto_mean (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
    (hw : ∀ i ∈ s, 0 < w i) :
    Tendsto (mean s w f) atTop (𝓝 (s.sup' hs f)) := by
  let m := s.sup' hs f
  have positive : 0 < topMass s w f m := topMass_pos s hs w f hw
  have topMoment : topMass s (w * f) f m = topMass s w f m * m := by
    unfold topMass
    rw [Finset.sum_mul]
    refine Finset.sum_congr rfl fun i _ => ?_
    by_cases h : f i = m <;> simp [h]
  have quotient := (tendsto_scaled_partition s hs (w * f) f).div
    (tendsto_scaled_partition s hs w f) positive.ne'
  change Tendsto (fun x => (partition s (w * f) f x * exp (x * -m)) /
      (partition s w f x * exp (x * -m))) atTop
    (𝓝 (topMass s (w * f) f m / topMass s w f m)) at quotient
  unfold mean
  simpa only [mul_div_mul_right _ _ (exp_ne_zero _), topMoment,
    mul_div_cancel_left₀ _ positive.ne', m] using quotient


section TwoSupports
variable (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ) (hw : ∀ i ∈ s, 0 < w i)
variable (t : Finset β) (ht : t.Nonempty) (v g : β → ℝ) (hv : ∀ j ∈ t, 0 < v j)
include hw hv

/-- The independent tilts may have different supports, dimensions and ties. -/
theorem tendsto_mean_sub :
    Tendsto (fun x => mean s w f x - mean t v g x) atTop (𝓝 (s.sup' hs f - t.sup' ht g)) :=
  (tendsto_mean s hs w f hw).sub (tendsto_mean t ht v g hv)

include hs ht

theorem hasDerivAt_logPartition_sub (x : ℝ) :
    HasDerivAt (fun z => logPartition s w f z - logPartition t v g z)
      (mean s w f x - mean t v g x) x :=
  (hasDerivAt_logPartition s hs w f hw x).sub (hasDerivAt_logPartition t ht v g hv x)

/-- The limiting slope is the difference of supported maxima. -/
theorem tendsto_deriv_logPartition_sub :
    Tendsto (deriv (fun x => logPartition s w f x - logPartition t v g x))
      atTop (𝓝 (s.sup' hs f - t.sup' ht g)) := by
  have slope : deriv (fun x => logPartition s w f x - logPartition t v g x) =
      fun x => mean s w f x - mean t v g x :=
    funext fun x => (hasDerivAt_logPartition_sub s hs w f hw t ht v g hv x).deriv
  rw [slope]
  exact tendsto_mean_sub s hs w f hw t ht v g hv

end TwoSupports
end SupportMaxima
