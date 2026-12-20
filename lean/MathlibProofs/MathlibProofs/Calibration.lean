module
public import MathlibProofs.Curvature
public import MathlibProofs.Concentration

@[expose] public section

/-!
# Inverting a finite policy tilt

On the positive base support, the effective score is J − γ K_c and the
fixed weight absorbs the stream costs. A nonconstant score identifies
the coupling from the expected score. KL to the fixed zero-coupling
law also identifies it on the nonnegative ray. This second statement
concerns a fixed reference, distinct from the product of current marginals.
-/

open Real Set SupportMaxima MathlibProofs.Curvature MathlibProofs.Concentration
noncomputable section
namespace MathlibProofs.Calibration

variable {α : Type*} (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)
  (hw : ∀ i ∈ s, 0 < w i) (hne : ∃ i ∈ s, ∃ j ∈ s, f i ≠ f j)

def baselineKL (x : ℝ) : ℝ :=
  ∑ i ∈ s, posterior s w f x i * log (posterior s w f x i / posterior s w f 0 i)

include hs hw

theorem baselineKL_eq (x : ℝ) :
    baselineKL s w f x = x * mean s w f x - (logPartition s w f x - logPartition s w f 0) := by
  have hx := (partition_pos s hs w f hw x).ne'
  have h0 := (partition_pos s hs w f hw 0).ne'
  have total : ∑ i ∈ s, posterior s w f x i = 1 := by
    exact posterior_unit s hs w f hw x
  have avg : ∑ i ∈ s, posterior s w f x i * f i = mean s w f x := by
    unfold mean posterior
    simp only [div_mul_eq_mul_div, ← Finset.sum_div]
    congr 1
    unfold partition
    apply Finset.sum_congr rfl
    intro i _
    simp only [Pi.mul_apply]
    ring
  have ratio (i : α) (hi : i ∈ s) :
      log (posterior s w f x i / posterior s w f 0 i) =
        x * f i - (logPartition s w f x - logPartition s w f 0) := by
    have hp := (hw i hi).ne'
    have he := (exp_pos (x * f i)).ne'
    unfold posterior logPartition
    simp only [zero_mul, exp_zero, mul_one]
    rw [log_div (div_ne_zero (mul_ne_zero hp he) hx) (div_ne_zero hp h0),
        log_div (mul_ne_zero hp he) hx, log_div hp h0, log_mul hp he, log_exp]
    ring
  unfold baselineKL
  rw [← avg, ← one_mul (logPartition s w f x - logPartition s w f 0), ← total,
    Finset.mul_sum, Finset.sum_mul, ← Finset.sum_sub_distrib]
  apply Finset.sum_congr rfl
  intro i hi
  rw [ratio i hi]
  ring

theorem hasDerivAt_baselineKL (x : ℝ) :
    HasDerivAt (baselineKL s w f) (x * tiltedVariance s w f x) x := by
  rw [funext (baselineKL_eq s hs w f hw)]
  convert ((hasDerivAt_id' x).mul (hasDerivAt_mean s hs w f hw x)).sub
    ((hasDerivAt_logPartition s hs w f hw x).sub_const (logPartition s w f 0)) using 1
  ring

include hne

theorem variance_pos (x : ℝ) : 0 < tiltedVariance s w f x := by
  refine div_pos (Finset.sum_pos' (fun i hi =>
    mul_nonneg (mul_pos (hw i hi) (exp_pos _)).le (sq_nonneg _)) ?_)
    (partition_pos s hs w f hw x)
  obtain ⟨i, hi, j, hj, hij⟩ := hne
  have diff : ∃ k ∈ s, f k ≠ mean s w f x := by
    by_cases h : f i = mean s w f x
    · exact ⟨j, hj, fun e => hij (h.trans e.symm)⟩
    · exact ⟨i, hi, h⟩
  obtain ⟨k, hk, h⟩ := diff
  exact ⟨k, hk, mul_pos (mul_pos (hw k hk) (exp_pos _)) (sq_pos_of_ne_zero (sub_ne_zero.mpr h))⟩

theorem strictMono_mean : StrictMono (mean s w f) := by
  apply strictMono_of_deriv_pos
  intro x
  rw [(hasDerivAt_mean s hs w f hw x).deriv]
  exact variance_pos s hs w f hw hne x

theorem calibrate_mean {a b y : ℝ} (hab : a ≤ b) (hy : y ∈ Icc (mean s w f a) (mean s w f b)) :
    ∃! x, x ∈ Icc a b ∧ mean s w f x = y := by
  have hc : Continuous (mean s w f) :=
    continuous_iff_continuousAt.mpr fun x => (hasDerivAt_mean s hs w f hw x).continuousAt
  obtain ⟨x, hx, e⟩ := intermediate_value_Icc hab hc.continuousOn hy
  exact ⟨x, ⟨hx, e⟩, fun z hz => (strictMono_mean s hs w f hw hne).injective (hz.2.trans e.symm)⟩

theorem strictMonoOn_baselineKL : StrictMonoOn (baselineKL s w f) (Ici 0) := by
  apply strictMonoOn_of_deriv_pos (convex_Ici _)
  · exact fun x _ => (hasDerivAt_baselineKL s hs w f hw x).continuousAt.continuousWithinAt
  rw [interior_Ici]
  intro x hx
  rw [(hasDerivAt_baselineKL s hs w f hw x).deriv]
  exact mul_pos hx (variance_pos s hs w f hw hne x)

end MathlibProofs.Calibration
