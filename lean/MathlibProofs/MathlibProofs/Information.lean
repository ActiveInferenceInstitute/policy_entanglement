module
public import MathlibProofs.FiniteKL

@[expose] public section

/-!
# Product projection and policy separation

All sums use natural logarithms. The quotient by joint entropy is defined
as an information measure only when joint entropy is positive.
-/
noncomputable section
namespace MathlibProofs.Information
open Real

variable {A : Type*} [Fintype A] {K : ℕ}

def entropy (p : A → ℝ) : ℝ := -(∑ a, p a * log (p a))

def divergence (p r : A → ℝ) : ℝ := ∑ a, p a * log (p a / r a)

theorem divergence_pos (p r : A → ℝ) (hp : ∀ a, 0 < p a) (hr : ∀ a, 0 < r a)
    (hpn : ∑ a, p a = 1) (hrn : ∑ a, r a = 1) (hne : p ≠ r) :
    0 < divergence p r := by
  have lower (a : A) : p a - r a ≤ p a * log (p a / r a) := by
    have h := mul_le_mul_of_nonneg_left (log_le_sub_one_of_pos (div_pos (hr a) (hp a))) (hp a).le
    rw [log_div (hr a).ne' (hp a).ne', mul_sub, mul_sub, mul_div_cancel₀ _ (hp a).ne'] at h
    rw [log_div (hp a).ne' (hr a).ne']
    linarith
  obtain ⟨a, ha⟩ := Function.ne_iff.mp hne
  have h := mul_lt_mul_of_pos_left (log_lt_sub_one_of_pos (div_pos (hr a) (hp a))
    (fun he => ha ((div_eq_one_iff_eq (hp a).ne').mp he).symm)) (hp a)
  rw [log_div (hr a).ne' (hp a).ne', mul_sub, mul_sub, mul_div_cancel₀ _ (hp a).ne'] at h
  have strict : p a - r a < p a * log (p a / r a) := by
    rw [log_div (hp a).ne' (hr a).ne']
    linarith
  calc
    0 = ∑ i, (p i - r i) := by rw [Finset.sum_sub_distrib, hpn, hrn, sub_self]
    _ < _ := Finset.sum_lt_sum (fun i _ => lower i) ⟨a, Finset.mem_univ _, strict⟩

variable [DecidableEq A] (q : (Fin K → A) → ℝ)

def projection (i : Fin K → A) : ℝ := ∏ k, streamMarginal q k (i k)
def totalCorrelation : ℝ := (∑ k, entropy (streamMarginal q k)) - entropy q

private theorem proj_pos (hq : ∀ i, 0 < q i) (i : Fin K → A) :
    0 < projection q i :=
  Finset.prod_pos fun k _ => streamMarginal_pos q hq k (i k)

private theorem proj_unit (hn : ∑ i, q i = 1) :
    ∑ i, projection q i = 1 := by
  unfold projection
  rw [← Fintype.prod_sum]
  exact Finset.prod_eq_one fun k _ => (streamMarginal_sum_eq_total q k).trans hn

theorem entropy_gap (hq : ∀ i, 0 < q i) :
    totalCorrelation q = divergence q (projection q) := by
  have eq : ∀ i, q i * log (q i / projection q i) =
      q i * log (q i) - q i * log (projection q i) := fun i => by
    rw [log_div (hq i).ne' (proj_pos q hq i).ne', mul_sub]
  simp only [divergence, eq, Finset.sum_sub_distrib]
  simp only [projection,
    expected_log_mProjection q (streamMarginal_pos q hq), totalCorrelation, entropy,
    Finset.sum_neg_distrib]
  ring

/-- The residual is evaluated under the projection rather than the original joint. -/
theorem pythagorean (hq : ∀ i, 0 < q i) (hn : ∑ i, q i = 1)
    (r : Fin K → A → ℝ) (hr : ∀ k a, 0 < r k a) (hrn : ∀ k, ∑ a, r k a = 1) :
    let p := fun i : Fin K → A => ∏ k, r k (i k)
    divergence q p = totalCorrelation q + divergence (projection q) p := by
  intro p
  rw [entropy_gap q hq]
  have cross := crossTerm_matches_of_equal_marginals q (projection q) p
    (fun k a => log (streamMarginal q k a / r k a))
    (logDiv_prod_separates (streamMarginal q) r (streamMarginal_pos q hq) hr)
    (fun k a => (streamMarginal_productDist (streamMarginal q) k
      (fun j _ => (streamMarginal_sum_eq_total q j).trans hn) a).symm)
  exact (entanglement_decomposition_generalK q r hq hr hn hrn).2.1.trans
    (congrArg (fun t => divergence q (projection q) + t) cross)

theorem zero_iff_product (hq : ∀ i, 0 < q i) (hn : ∑ i, q i = 1) :
    totalCorrelation q = 0 ↔ q = projection q := by
  rw [entropy_gap q hq]
  constructor
  · intro h
    by_contra hne
    exact (divergence_pos q (projection q) hq (proj_pos q hq) hn (proj_unit q hn) hne).ne' h
  · intro he
    rw [← he]
    exact klReal_self_eq_zero q hq

theorem marginal_entropy_le (hq : ∀ i, 0 < q i) (k : Fin K) :
    entropy (streamMarginal q k) ≤ entropy q := by
  unfold entropy
  rw [← sum_mul_proj_eq_sum_streamMarginal q k (fun a => log (streamMarginal q k a))]
  apply neg_le_neg
  refine Finset.sum_le_sum fun i _ => mul_le_mul_of_nonneg_left
    (log_le_log (hq i) ?_) (hq i).le
  unfold streamMarginal
  have h := Finset.single_le_sum (f := fun j => if j k = i k then q j else 0)
    (fun j _ => by split <;> [exact (hq j).le; exact le_rfl]) (Finset.mem_univ i)
  simpa using h

/-- The leakage interval scales with the number of streams. -/
theorem leakage_bounds (hq : ∀ i, 0 < q i) (hn : ∑ i, q i = 1) (hH : 0 < entropy q) :
    0 ≤ totalCorrelation q / entropy q ∧ totalCorrelation q / entropy q ≤ (K : ℝ) - 1 := by
  constructor
  · rw [entropy_gap q hq]
    exact div_nonneg (multiInformation_nonneg_at_joint q hq hn) hH.le
  · rw [div_le_iff₀ hH, totalCorrelation, sub_mul, one_mul]
    gcongr
    simpa using Finset.sum_le_sum (s := Finset.univ) (fun k _ => marginal_entropy_le q hq k)

/-- Separation is the complement of normalized dependence. -/
theorem separation (hq : ∀ i, 0 < q i) (hn : ∑ i, q i = 1) (hH : 0 < entropy q) :
    let sep := (2 * entropy q - ∑ k, entropy (streamMarginal q k)) / entropy q
    sep = 1 - divergence q (projection q) / entropy q ∧ (sep = 1 ↔ q = projection q) := by
  intro sep
  have h : sep = 1 - totalCorrelation q / entropy q := by
    unfold sep totalCorrelation
    field_simp
    ring
  rw [h, ← entropy_gap q hq]
  simp [hH.ne', zero_iff_product q hq hn]

end MathlibProofs.Information
