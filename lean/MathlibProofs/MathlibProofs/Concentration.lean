module
public import MathlibProofs.TopMass

@[expose] public section

/-!
# Concentration on a finite positive support

The index set s contains exactly the possible states. The incoming weights
need not sum to one. Several cells may share the maximum.
-/
noncomputable section
namespace MathlibProofs.Concentration

open Filter Topology Real SupportMaxima
variable {α : Type*} (s : Finset α) (hs : s.Nonempty) (w f : α → ℝ)

/-- Finite-coupling law on the given support. -/
def posterior (x : ℝ) (i : α) : ℝ :=
  w i * exp (x * f i) / partition s w f x

/-- Restrict and renormalize the initial law on the entire maximizing set. -/
def limitingLaw (m : ℝ) (i : α) : ℝ :=
  (if f i = m then w i else 0) / topMass s w f m

/-- KL on nonnegative finite laws with the infinite-cost convention for
a positive trial mass outside the reference support. -/
def divergence (q p : α → ℝ) : WithTop ℝ := by
  classical
  exact if ∃ i ∈ s, 0 < q i ∧ p i = 0 then ⊤ else
    ↑(∑ i ∈ s, q i * log (q i / p i))

variable (hw : ∀ i ∈ s, 0 < w i)
include hs hw

theorem posterior_unit (x : ℝ) : ∑ i ∈ s, posterior s w f x i = 1 := by
  simp only [posterior, ← Finset.sum_div]
  exact div_self (partition_pos s hs w f hw x).ne'

theorem limit_unit : ∑ i ∈ s, limitingLaw s w f (s.sup' hs f) i = 1 := by
  simp only [limitingLaw, ← Finset.sum_div]
  exact div_self (topMass_pos s hs w f hw).ne'

theorem posterior_limit (i : α) (hi : i ∈ s) :
    Tendsto (fun x => posterior s w f x i) atTop
      (𝓝 (limitingLaw s w f (s.sup' hs f) i)) := by
  let m := s.sup' hs f
  have num : Tendsto (fun x => w i * exp (x * f i) * exp (x * -m)) atTop
      (𝓝 (if f i = m then w i else 0)) := by
    simp only [mul_assoc, ← exp_add, ← mul_add, ← sub_eq_add_neg]
    by_cases he : f i = m
    · simp [he]
    · have hn : f i - m < 0 := sub_neg.mpr (lt_of_le_of_ne (Finset.le_sup' f hi) he)
      have decay : Tendsto (fun x : ℝ => exp (x * (f i - m))) atTop (𝓝 0) :=
        tendsto_exp_atBot.comp (tendsto_id.atTop_mul_const_of_neg hn)
      simpa [he] using decay.const_mul (w i)
  have ratio := num.div (tendsto_scaled_partition s hs w f) (topMass_pos s hs w f hw).ne'
  refine ratio.congr' (Eventually.of_forall fun x => ?_)
  exact mul_div_mul_right _ _ (exp_ne_zero _)

omit hw in
/-- Conditioning on the maximum removes the common exponential tilt. -/
theorem top_probability (x : ℝ) :
    topMass s (posterior s w f x) f (s.sup' hs f) =
      topMass s w f (s.sup' hs f) * exp (x * s.sup' hs f) / partition s w f x := by
  unfold topMass
  rw [Finset.sum_mul, Finset.sum_div]
  refine Finset.sum_congr rfl fun i _ => ?_
  by_cases he : f i = s.sup' hs f <;> simp [he, posterior]

theorem kl_identity (x : ℝ) :
    (∑ i ∈ s, limitingLaw s w f (s.sup' hs f) i *
        log (limitingLaw s w f (s.sup' hs f) i / posterior s w f x i)) =
      -log (topMass s (posterior s w f x) f (s.sup' hs f)) := by
  rw [top_probability s hs w f x]
  let m := s.sup' hs f
  let c := topMass s w f m * exp (x * m) / partition s w f x
  calc
    _ = ∑ i ∈ s, limitingLaw s w f m i * (-log c) := by
      refine Finset.sum_congr rfl fun i hi => ?_
      by_cases h : f i = m
      · have hr : limitingLaw s w f m i / posterior s w f x i = c⁻¹ := by
          simp only [limitingLaw, h, ite_true, posterior, c, inv_div]
          have hi' := (hw i hi).ne'
          field_simp
        change limitingLaw s w f m i * log (limitingLaw s w f m i / _) = _
        rw [hr, log_inv]
      · simp [limitingLaw, m] at h ⊢
        simp [h]
    _ = _ := by rw [← Finset.sum_mul, limit_unit s hs w f hw, one_mul]

theorem kl_tendsto_zero :
    Tendsto (fun x => ∑ i ∈ s, limitingLaw s w f (s.sup' hs f) i *
      log (limitingLaw s w f (s.sup' hs f) i / posterior s w f x i)) atTop (𝓝 0) := by
  simp_rw [kl_identity s hs w f hw, top_probability s hs w f]
  have lim := (PolicyTopMass.centered_limit s hs w f hw).sub_const
    (log (topMass s w f (s.sup' hs f)))
  rw [sub_self] at lim
  refine lim.congr' (Eventually.of_forall fun x => ?_)
  dsimp only
  rw [log_div (mul_pos (topMass_pos s hs w f hw) (exp_pos _)).ne'
      (partition_pos s hs w f hw x).ne',
    log_mul (topMass_pos s hs w f hw).ne' (exp_pos _).ne', log_exp, logPartition]
  ring

/-- The finite real expression coincides with the extended divergence. -/
theorem forward_divergence (x : ℝ) :
    divergence s (limitingLaw s w f (s.sup' hs f)) (posterior s w f x) =
      ↑(-log (topMass s (posterior s w f x) f (s.sup' hs f))) := by
  have ok : ¬∃ i ∈ s, 0 < limitingLaw s w f (s.sup' hs f) i ∧ posterior s w f x i = 0 := by
    rintro ⟨i, hi, _, he⟩
    exact (div_pos (mul_pos (hw i hi) (exp_pos _)) (partition_pos s hs w f hw x)).ne' he
  unfold divergence
  rw [ite_eq_right ok, kl_identity s hs w f hw x]

theorem concentration_threshold (ε : ℝ) (hε : 0 < ε) :
    ∃ x₀ : ℝ, 0 < x₀ ∧ ∀ x ≥ x₀,
      divergence s (limitingLaw s w f (s.sup' hs f)) (posterior s w f x) ≤ ↑ε := by
  have bound := (kl_tendsto_zero s hs w f hw).eventually (gt_mem_nhds hε)
  obtain ⟨x₀, hx⟩ := eventually_atTop.1 (bound.and (eventually_gt_atTop 0))
  refine ⟨x₀, (hx x₀ le_rfl).2, fun x h => ?_⟩
  rw [forward_divergence s hs w f hw, ← kl_identity s hs w f hw, WithTop.coe_le_coe]
  exact le_of_lt (hx x h).1

theorem reverse_infinite (x : ℝ) (hloss : ∃ i ∈ s, f i < s.sup' hs f) :
    divergence s (posterior s w f x) (limitingLaw s w f (s.sup' hs f)) = ⊤ := by
  obtain ⟨i, hi, hlt⟩ := hloss
  unfold divergence
  exact ite_eq_left ⟨i, hi, div_pos (mul_pos (hw i hi) (exp_pos _)) (partition_pos s hs w f hw x),
    by simp [limitingLaw, hlt.ne]⟩

end MathlibProofs.Concentration
