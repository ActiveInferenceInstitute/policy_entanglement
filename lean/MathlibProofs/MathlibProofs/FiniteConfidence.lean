module
public import MathlibProofs.SupportMaxima

@[expose] public section

/-!
# Confidence by inverting a fixed mixture of finite likelihoods

The mixed law is chosen before seeing the data. The first bound is for
a fixed data set size. The recursive bound allows repeated inspection
up to any finite horizon under predictable, history-dependent kernels.
-/

noncomputable section
namespace MathlibProofs.FiniteConfidence

open Real
variable {X G : Type*} [Fintype X] [Fintype G]

/-- Rejection on a strict inequality retains equality in the confidence set. -/
theorem rejection_bound (p m : X → ℝ) (hm : ∀ i, 0 ≤ m i)
    (hu : ∑ i, m i = 1) {a : ℝ} (ha : 0 ≤ a) :
    (∑ i, if p i < a * m i then p i else 0) ≤ a := by
  calc
    _ ≤ ∑ i, a * m i := Finset.sum_le_sum fun i _ => by
      split
      · exact le_of_lt (by assumption)
      · exact mul_nonneg ha (hm i)
    _ = a := by rw [← Finset.mul_sum, hu, mul_one]

/-- The observation need not be an independent sample. Each component
only has to be a probability law on the common finite sample space. -/
theorem mixture_coverage (p : X → ℝ) (q : G → X → ℝ) (w : G → ℝ)
    (hp : ∑ i, p i = 1) (hq : ∀ g i, 0 ≤ q g i) (hu : ∀ g, ∑ i, q g i = 1)
    (hw : ∀ g, 0 ≤ w g) (hw1 : ∑ g, w g = 1) {a : ℝ} (ha : 0 ≤ a) :
    1 - a ≤ ∑ i, if a * (∑ g, w g * q g i) ≤ p i then p i else 0 := by
  let m := fun i => ∑ g, w g * q g i
  have hm : ∀ i, 0 ≤ m i := fun i =>
    Finset.sum_nonneg fun g _ => mul_nonneg (hw g) (hq g i)
  have hu' : ∑ i, m i = 1 := by
    unfold m
    rw [Finset.sum_comm]
    simp_rw [← Finset.mul_sum, hu, mul_one]
    exact hw1
  have he : (∑ i, if a * m i ≤ p i then p i else 0) +
      (∑ i, if p i < a * m i then p i else 0) = 1 := by
    rw [← Finset.sum_add_distrib, ← hp]
    apply Finset.sum_congr rfl
    intro i _
    rcases le_or_gt (a * m i) (p i) with h | h
    · simp [h, h.not_gt]
    · simp [h, h.not_ge]
  change 1 - a ≤ ∑ i, if a * m i ≤ p i then p i else 0
  linarith [rejection_bound p m hm hu' ha]

/-- Common positive factors, such as observation likelihoods invariant
under the fitted parameter, cancel from the comparison in log space. -/
theorem log_cutoff {p m a c : ℝ} (hp : 0 < p) (hm : 0 < m) (ha : 0 < a) (hc : 0 < c) :
    a * (c * m) ≤ c * p ↔ log a + log m ≤ log p := by
  rw [mul_left_comm, mul_le_mul_iff_right₀ hc, ← log_mul ha.ne' hm.ne']
  exact (log_le_log_iff (mul_pos ha hm) hp).symm

/-- A probability kernel indexed by the observed history, most recent first. -/
structure Kernel (X : Type*) [Fintype X] where
  prob : List X → X → ℝ
  nonneg : ∀ h i, 0 ≤ prob h i
  unit : ∀ h, ∑ i, prob h i = 1

/-- Conditional probability under p of crossing by the given finite horizon.
The current true likelihood is t. Each alternative carries its likelihood
times its prespecified weight times the desired error probability. -/
def crossing (p : Kernel X) (q : G → Kernel X) :
    ℕ → List X → ℝ → (G → ℝ) → ℝ
  | 0, _, t, r => if t < ∑ g, r g then 1 else 0
  | n + 1, h, t, r => if t < ∑ g, r g then 1 else
      ∑ i, p.prob h i * crossing p q n (i :: h) (t * p.prob h i)
        (fun g => r g * (q g).prob h i)

theorem crossing_bound (p : Kernel X) (q : G → Kernel X)
    (n : ℕ) (h : List X) (t : ℝ) (r : G → ℝ) (hr : ∀ g, 0 ≤ r g) :
    t * crossing p q n h t r ≤ ∑ g, r g := by
  induction n generalizing h t r with
  | zero =>
    rw [crossing]
    split
    · rw [mul_one]
      exact le_of_lt (by assumption)
    · rw [mul_zero]
      exact Finset.sum_nonneg fun g _ => hr g
  | succ n ih =>
    rw [crossing]
    split
    · rw [mul_one]
      exact le_of_lt (by assumption)
    · rw [Finset.mul_sum]
      calc
        _ ≤ ∑ i, ∑ g, r g * (q g).prob h i := by
          apply Finset.sum_le_sum
          intro i _
          rw [← mul_assoc]
          exact ih (i :: h) (t * p.prob h i) _ (fun g => mul_nonneg (hr g) ((q g).nonneg h i))
        _ = ∑ g, r g := by
          rw [Finset.sum_comm]
          simp_rw [← Finset.mul_sum, Kernel.unit, mul_one]

/-- The probability of ever excluding the true parameter is bounded by a
even if the analyst stops at a data-dependent time up to n. -/
theorem anytime_finite (p : Kernel X) (q : G → Kernel X) (w : G → ℝ)
    (hw : ∀ g, 0 ≤ w g) (hu : ∑ g, w g = 1) {a : ℝ} (ha : 0 ≤ a) (n : ℕ) :
    crossing p q n [] 1 (fun g => a * w g) ≤ a := by
  have h := crossing_bound p q n [] 1 (fun g => a * w g) (fun g => mul_nonneg ha (hw g))
  rwa [one_mul, ← Finset.mul_sum, hu, mul_one] at h

/-- An observation arrives before the action is drawn. The conditional
action law may use that observation and the complete earlier history. -/
def observationActionKernel {O A : Type*} [Fintype O] [Fintype A]
    (obs : List (O × A) → O → ℝ) (act : List (O × A) → O → A → ℝ)
    (ho : ∀ h o, 0 ≤ obs h o) (hu : ∀ h, ∑ o, obs h o = 1)
    (ha : ∀ h o i, 0 ≤ act h o i) (hv : ∀ h o, ∑ i, act h o i = 1) : Kernel (O × A) where
  prob h z := obs h z.1 * act h z.1 z.2
  nonneg h z := mul_nonneg (ho h z.1) (ha h z.1 z.2)
  unit h := by
    rw [Fintype.sum_prod_type]
    simp_rw [← Finset.mul_sum, hv, mul_one]
    exact hu h

/-- For a common positive observation probability, full-step and conditional
action likelihood comparisons agree, including ties. -/
theorem observed_step_cutoff (c t p : ℝ) (r q : G → ℝ) (hc : 0 < c) :
    (∑ g, r g * (c * q g)) ≤ t * (c * p) ↔ (∑ g, r g * q g) ≤ t * p := by
  simp_rw [mul_left_comm _ c, ← Finset.mul_sum]
  exact mul_le_mul_iff_right₀ hc

end MathlibProofs.FiniteConfidence
