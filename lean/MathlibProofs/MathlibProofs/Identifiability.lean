module
public import MathlibProofs.Concentration

@[expose] public section

/-!
# Observational equivalence on a common positive support

Two finite policy laws coincide exactly when their log weights differ
by one additive constant. This distinguishes learning the strength of
a known tilt from learning its scale or its component potentials.
-/

open Real SupportMaxima MathlibProofs.Concentration
noncomputable section
namespace MathlibProofs.Identifiability

variable {A : Type*} (s : Finset A) (hs : s.Nonempty) (w f : A → ℝ)
  (hw : ∀ i ∈ s, 0 < w i)

include hs hw

theorem log_posterior (x : ℝ) {i : A} (hi : i ∈ s) :
    log (posterior s w f x i) = log (w i) + x * f i - logPartition s w f x := by
  have hp := (hw i hi).ne'
  have he := (exp_pos (x * f i)).ne'
  unfold posterior logPartition
  rw [log_div (mul_ne_zero hp he) (partition_pos _ hs _ _ hw x).ne', log_mul hp he, log_exp]

theorem same_law_iff (v g : A → ℝ) (hv : ∀ i ∈ s, 0 < v i) (x y : ℝ) :
    (∀ i ∈ s, posterior s w f x i = posterior s v g y i) ↔
    ∃ c : ℝ, ∀ i ∈ s, log (w i) + x * f i = log (v i) + y * g i + c := by
  constructor
  · intro h
    refine ⟨logPartition s w f x - logPartition s v g y, ?_⟩
    intro i hi
    have hlog := congrArg log (h i hi)
    rw [log_posterior s hs w f hw x hi, log_posterior s hs v g hv y hi] at hlog
    linarith
  · rintro ⟨c, h⟩
    have term (i : A) (hi : i ∈ s) :
        w i * exp (x * f i) = v i * exp (y * g i) * exp c := by
      have he := congrArg exp (h i hi)
      rwa [exp_add, exp_log (hw i hi), exp_add, exp_add, exp_log (hv i hi)] at he
    have hz : partition s w f x = partition s v g y * exp c := by
      unfold partition
      rw [Finset.sum_mul]
      exact Finset.sum_congr rfl term
    intro i hi
    unfold posterior
    rw [term i hi, hz, mul_div_mul_right _ _ (exp_pos c).ne']

/-- Nonconstant effective scores identify a scalar coupling at fixed base. -/
theorem fixed_score_iff (x y : ℝ) :
    (∀ i ∈ s, posterior s w f x i = posterior s w f y i) ↔
    x = y ∨ ∀ i ∈ s, ∀ j ∈ s, f i = f j := by
  rw [same_law_iff s hs w f hw w f hw]
  constructor
  · rintro ⟨c, h⟩
    by_cases he : x = y
    · exact Or.inl he
    right
    intro i hi j hj
    have hz : (x - y) * (f i - f j) = 0 := by
      linarith [h i hi, h j hj]
    exact sub_eq_zero.mp ((mul_eq_zero.mp hz).resolve_left (sub_ne_zero.mpr he))
  · rintro (rfl | h)
    · exact ⟨0, fun _ _ => (add_zero _).symm⟩
    obtain ⟨i, hi⟩ := hs
    exact ⟨(x - y) * f i, fun j hj => by
      rw [h j hj i hi]
      ring⟩

/-- A free scale for the statistic prevents separate recovery of the strength. -/
theorem rescale (x r : ℝ) (hr : r ≠ 0) :
    ∀ i ∈ s, posterior s w f x i = posterior s w (fun j => r * f j) (x / r) i := by
  apply (same_law_iff s hs w f hw w _ hw _ _).mpr
  exact ⟨0, fun i _ => by simp only [add_zero, ← mul_assoc, div_mul_cancel₀ _ hr]⟩

end MathlibProofs.Identifiability
