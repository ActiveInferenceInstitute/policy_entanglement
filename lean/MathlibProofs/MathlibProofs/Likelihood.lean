module
public import MathlibProofs.Calibration
public import MathlibProofs.Identifiability

@[expose] public section

/-!
# Estimation from observed finite choices

Condition on each realized past. Supports, base weights and effective
statistics may vary by decision but must remain fixed as the candidate
coupling varies. A single informative decision suffices for strictness.
-/

open Real Set SupportMaxima MathlibProofs.Curvature MathlibProofs.Concentration
noncomputable section
namespace MathlibProofs.Likelihood

variable {ι A : Type*} [Fintype ι] (s : ι → Finset A) (w f : ι → A → ℝ)
  (a : ι → A) (ha : ∀ i, a i ∈ s i) (hw : ∀ i j, j ∈ s i → 0 < w i j)

def logLikelihood (x : ℝ) : ℝ :=
  ∑ i, log (posterior (s i) (w i) (f i) x (a i))

def score (x : ℝ) : ℝ :=
  ∑ i, (f i (a i) - mean (s i) (w i) (f i) x)

def information (x : ℝ) : ℝ :=
  ∑ i, tiltedVariance (s i) (w i) (f i) x

include ha hw

theorem hasDerivAt_logLikelihood (x : ℝ) :
    HasDerivAt (logLikelihood s w f a) (score s w f a x) x := by
  unfold logLikelihood score
  apply HasDerivAt.fun_sum (A := fun i y => log (posterior (s i) (w i) (f i) y (a i)))
  intro i _
  have hs : (s i).Nonempty := ⟨a i, ha i⟩
  have eq : (fun y => log (posterior (s i) (w i) (f i) y (a i))) =
      (fun y => log (w i (a i)) + y * f i (a i) - logPartition (s i) (w i) (f i) y) := by
    funext y
    exact Identifiability.log_posterior _ hs _ _ (hw i) y (ha i)
  rw [eq]
  simpa only [one_mul] using
    (((hasDerivAt_id' x).mul_const (f i (a i))).const_add (log (w i (a i)))).fun_sub
      (hasDerivAt_logPartition _ hs _ (f i) (hw i) x)

theorem hasDerivAt_score (x : ℝ) :
    HasDerivAt (score s w f a) (-information s w f x) x := by
  unfold score information
  rw [← Finset.sum_neg_distrib]
  apply HasDerivAt.fun_sum (A := fun i y => f i (a i) - mean (s i) (w i) (f i) y)
  intro i _
  exact (hasDerivAt_mean _ ⟨a i, ha i⟩ _ _ (hw i) x).const_sub _

/-- The intersection of a likelihood superlevel set and the search
bracket is an interval, including the non-identifiable case. -/
theorem convex_confidence (lo hi cutoff : ℝ) :
    Convex ℝ {x ∈ Icc lo hi | cutoff ≤ logLikelihood s w f a x} := by
  have h := hasDerivAt_logLikelihood s w f a ha hw
  have d : deriv (logLikelihood s w f a) = score s w f a := funext fun x => (h x).deriv
  apply ConcaveOn.convex_ge
  apply concaveOn_of_deriv2_nonpos (convex_Icc lo hi)
  · exact fun x _ => (h x).continuousAt.continuousWithinAt
  · exact fun x _ => (h x).differentiableAt.differentiableWithinAt
  · rw [d]
    exact fun x _ => (hasDerivAt_score s w f a ha hw x).differentiableAt.differentiableWithinAt
  · intro x _
    change deriv (deriv (logLikelihood s w f a)) x ≤ 0
    rw [d, (hasDerivAt_score s w f a ha hw x).deriv]
    exact neg_nonpos.mpr (Finset.sum_nonneg fun i _ =>
      tiltedVariance_nonneg _ ⟨a i, ha i⟩ _ _ (hw i) x)

variable (hne : ∃ i, ∃ j ∈ s i, ∃ k ∈ s i, f i j ≠ f i k)
include hne

theorem strictAnti_score : StrictAnti (score s w f a) := by
  apply strictAnti_of_deriv_neg
  intro x
  rw [(hasDerivAt_score s w f a ha hw x).deriv]
  apply neg_neg_of_pos
  obtain ⟨i, hi⟩ := hne
  exact Finset.sum_pos' (fun j _ => tiltedVariance_nonneg _ ⟨a j, ha j⟩ _ _ (hw j) x)
    ⟨i, Finset.mem_univ _, Calibration.variance_pos _ ⟨a i, ha i⟩ _ _ (hw i) hi x⟩

/-- A stationary interior point or the appropriate boundary sign gives
the unique constrained maximum. -/
theorem strict_max {lo hi x : ℝ} (_hx : x ∈ Icc lo hi)
    (left : x = lo ∨ 0 ≤ score s w f a x) (right : x = hi ∨ score s w f a x ≤ 0)
    {y : ℝ} (hy : y ∈ Icc lo hi) (hne' : y ≠ x) :
    logLikelihood s w f a y < logLikelihood s w f a x := by
  have h := hasDerivAt_logLikelihood s w f a ha hw
  have hs := strictAnti_score s w f a ha hw hne
  rcases lt_or_gt_of_ne hne' with hlt | hgt
  · have hp := left.resolve_left (ne_of_gt (hy.1.trans_lt hlt))
    have hm : StrictMonoOn (logLikelihood s w f a) (Iic x) := by
      apply strictMonoOn_of_deriv_pos (convex_Iic _)
      · exact fun z _ => (h z).continuousAt.continuousWithinAt
      rw [interior_Iic]
      intro z hz
      rw [(h z).deriv]
      exact hp.trans_lt (hs hz)
    exact hm hlt.le le_rfl hlt
  · have hp := right.resolve_left (ne_of_lt (hgt.trans_le hy.2))
    have hm : StrictAntiOn (logLikelihood s w f a) (Ici x) := by
      apply strictAntiOn_of_deriv_neg (convex_Ici _)
      · exact fun z _ => (h z).continuousAt.continuousWithinAt
      rw [interior_Ici]
      intro z hz
      rw [(h z).deriv]
      exact (hs hz).trans_le hp
    exact hm le_rfl hgt.le hgt

theorem constrained_mle {lo hi : ℝ} (hab : lo ≤ hi) :
    ∃! x, x ∈ Icc lo hi ∧ ∀ y ∈ Icc lo hi,
      logLikelihood s w f a y ≤ logLikelihood s w f a x := by
  have ex : ∃ x ∈ Icc lo hi, (x = lo ∨ 0 ≤ score s w f a x) ∧
      (x = hi ∨ score s w f a x ≤ 0) := by
    by_cases hl : score s w f a lo ≤ 0
    · exact ⟨lo, ⟨le_rfl, hab⟩, Or.inl rfl, Or.inr hl⟩
    by_cases hr : 0 ≤ score s w f a hi
    · exact ⟨hi, ⟨hab, le_rfl⟩, Or.inr hr, Or.inl rfl⟩
    have hc : Continuous (score s w f a) := continuous_iff_continuousAt.mpr fun x =>
      (hasDerivAt_score s w f a ha hw x).continuousAt
    obtain ⟨x, hx, he⟩ := intermediate_value_Icc' hab hc.continuousOn
      (show (0 : ℝ) ∈ Icc (score s w f a hi) (score s w f a lo)
        from ⟨le_of_not_ge hr, le_of_not_ge hl⟩)
    exact ⟨x, hx, Or.inr he.ge, Or.inr he.le⟩
  obtain ⟨x, hx, hl, hr⟩ := ex
  have h (y : ℝ) := strict_max s w f a ha hw hne hx hl hr (y := y)
  refine ⟨x, ⟨hx, fun y hy => ?_⟩, fun y hy => ?_⟩
  · by_cases he : y = x
    · exact le_of_eq (congrArg _ he)
    · exact (h y hy he).le
  · exact Classical.byContradiction fun he => (h y hy.1 he).not_ge (hy.2 x hx)

end MathlibProofs.Likelihood
