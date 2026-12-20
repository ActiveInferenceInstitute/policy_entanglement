module
public import MathlibProofs.SupportMaxima
public import MathlibProofs.FiniteKL

@[expose] public section

/-!
# Quadratic KL bounds for coupling and pinning selected marginals

For the zero-coupling policy law p and the combined score S = J − γ K_c,
the full posterior is the normalized exponential tilt of p. The derivative
of its forward KL to p is t times the tilted variance. Comparing derivatives
on the two half-lines gives the global bound without a local remainder.
Only scores on positive-mass states enter the estimate.
-/

noncomputable section
namespace MathlibProofs.CouplingTax

open Real Set SupportMaxima

section Tilt
variable {ι : Type*} [Fintype ι] (p S : ι → ℝ)

/-- Normalized exponential tilt of a finite reference law. -/
def tilt (t : ℝ) (i : ι) : ℝ :=
  p i * exp (t * S i) / partition Finset.univ p S t

/-- Weighted second moment minus the squared mean of the tilted score. -/
def scoreVariance (t : ℝ) : ℝ :=
  partition Finset.univ (p * S * S) S t / partition Finset.univ p S t -
    mean Finset.univ p S t ^ 2

variable (hp : ∀ i, 0 ≤ p i) (hpn : ∑ i, p i = 1)
include hp hpn

theorem tilt_partition_pos (t : ℝ) : 0 < partition Finset.univ p S t := by
  have hpos : 0 < ∑ i, p i := hpn.symm ▸ zero_lt_one
  obtain ⟨i, hi, hpi⟩ := (Finset.sum_pos_iff_of_nonneg (fun i _ => hp i)).mp hpos
  exact Finset.sum_pos' (fun j _ => mul_nonneg (hp j) (exp_pos _).le)
    ⟨i, hi, mul_pos hpi (exp_pos _)⟩

theorem tilt_sum (t : ℝ) : ∑ i, tilt p S t i = 1 := by
  unfold tilt
  rw [← Finset.sum_div]
  exact div_self (tilt_partition_pos p S hp hpn t).ne'

theorem tilt_nonneg (t : ℝ) (i : ι) : 0 ≤ tilt p S t i :=
  div_nonneg (mul_nonneg (hp i) (exp_pos _).le) (tilt_partition_pos p S hp hpn t).le

theorem tilt_pos_iff (t : ℝ) (i : ι) : 0 < tilt p S t i ↔ 0 < p i := by
  unfold tilt
  rw [lt_div_iff₀ (tilt_partition_pos p S hp hpn t), zero_mul, mul_pos_iff_of_pos_right (exp_pos _)]

/-- The log-ratio calculation uses positivity only on the common support. -/
theorem tilt_kl_eq (t : ℝ) :
    (∑ i, tilt p S t i * log (tilt p S t i / p i)) =
      t * mean Finset.univ p S t - logPartition Finset.univ p S t := by
  have hZ := tilt_partition_pos p S hp hpn t
  have hmean : (∑ i, tilt p S t i * S i) = mean Finset.univ p S t := by
    unfold mean
    rw [partition, Finset.sum_div]
    refine Finset.sum_congr rfl fun i _ => ?_
    simp only [tilt, partition, Pi.mul_apply]
    ring
  rw [← hmean]
  calc
    _ = ∑ i, (t * (tilt p S t i * S i) -
        tilt p S t i * logPartition Finset.univ p S t) := by
      refine Finset.sum_congr rfl fun i _ => ?_
      rcases (hp i).eq_or_lt with h | h
      · simp [tilt, ← h]
      · have hlog : log (tilt p S t i / p i) = t * S i - logPartition Finset.univ p S t := by
          rw [log_div ((tilt_pos_iff p S hp hpn t i).mpr h).ne' h.ne']
          unfold tilt logPartition
          rw [log_div (mul_pos h (exp_pos _)).ne' hZ.ne', log_mul h.ne' (exp_pos _).ne',
            log_exp]
          ring
        rw [hlog]
        ring
    _ = _ := by
      rw [Finset.sum_sub_distrib, ← Finset.mul_sum, ← Finset.sum_mul, tilt_sum p S hp hpn, one_mul]

theorem hasDerivAt_mean (t : ℝ) :
    HasDerivAt (mean Finset.univ p S) (scoreVariance p S t) t := by
  have hn := (tilt_partition_pos p S hp hpn t).ne'
  have hd := (hasDerivAt_partition Finset.univ (p * S) S t).div
    (hasDerivAt_partition Finset.univ p S t) hn
  unfold scoreVariance mean
  convert hd using 1
  field_simp

/-- The pointwise secant inequality for the square bounds its tilted
expectation. Completing the square in the mean gives the range bound. -/
theorem scoreVariance_le (a b : ℝ)
    (hS : ∀ i, 0 < p i → S i ∈ Icc a b) (t : ℝ) :
    scoreVariance p S t ≤ (b - a)^2 / 4 := by
  have hZ := tilt_partition_pos p S hp hpn t
  have hsec : partition Finset.univ (p * S * S) S t ≤
      (a + b) * partition Finset.univ (p * S) S t - a * b * partition Finset.univ p S t := by
    unfold partition
    rw [Finset.mul_sum, Finset.mul_sum, ← Finset.sum_sub_distrib]
    refine Finset.sum_le_sum fun i _ => ?_
    simp only [Pi.mul_apply]
    rcases (hp i).eq_or_lt with h | h
    · simp [← h]
    obtain ⟨ha, hb⟩ := hS i h
    have hterm := mul_nonneg (mul_nonneg (sub_nonneg.mpr ha) (sub_nonneg.mpr hb))
      (mul_pos h (exp_pos (t * S i))).le
    linarith only [hterm]
  have hm : partition Finset.univ (p * S * S) S t / partition Finset.univ p S t ≤
      (a + b) * mean Finset.univ p S t - a * b := by
    rw [div_le_iff₀ hZ, sub_mul, mul_assoc (a + b), mean, div_mul_cancel₀ _ hZ.ne']
    exact hsec
  unfold scoreVariance
  linarith only [hm, sq_nonneg (2 * mean Finset.univ p S t - a - b)]

/-- Global forward-KL bound for any finite normalized tilt, including
negative coupling, zero-mass states and a constant supported score. -/
theorem tilt_kl_le_quadratic (a b : ℝ) (hS : ∀ i, 0 < p i → S i ∈ Icc a b) (t : ℝ) :
    (∑ i, tilt p S t i * log (tilt p S t i / p i)) ≤ t^2 * (b - a)^2 / 8 := by
  let gap (x : ℝ) := x^2 * (b - a)^2 / 8 -
      (x * mean Finset.univ p S x - logPartition Finset.univ p S x)
  have hd (x : ℝ) : HasDerivAt gap
      (x * ((b - a)^2 / 4 - scoreVariance p S x)) x := by
    have hx := hasDerivAt_id' x
    have hlog : HasDerivAt (logPartition Finset.univ p S) (mean Finset.univ p S x) x :=
      (hasDerivAt_partition Finset.univ p S x).log (tilt_partition_pos p S hp hpn x).ne'
    have h := (((hx.pow 2).mul_const ((b - a)^2)).div_const 8).sub
      ((hx.mul (hasDerivAt_mean p S hp hpn x)).sub hlog)
    convert h using 1
    norm_num
    ring
  have dz : gap 0 = 0 := by simp [gap, logPartition, partition, hpn]
  have diff : Differentiable ℝ gap := fun x => (hd x).differentiableAt
  rw [tilt_kl_eq p S hp hpn, ← sub_nonneg]
  change 0 ≤ gap t
  rw [← dz]
  rcases le_total 0 t with ht | ht
  · have hm : MonotoneOn gap (Ici 0) := by
      apply monotoneOn_of_deriv_nonneg (convex_Ici _) diff.continuous.continuousOn diff.differentiableOn
      intro x hx
      rw [(hd x).deriv]
      exact mul_nonneg (show 0 ≤ x from interior_subset hx)
        (sub_nonneg.mpr (scoreVariance_le p S hp hpn a b hS x))
    exact hm le_rfl ht ht
  · have hm : AntitoneOn gap (Iic 0) := by
      apply antitoneOn_of_deriv_nonpos (convex_Iic _) diff.continuous.continuousOn diff.differentiableOn
      intro x hx
      rw [(hd x).deriv]
      exact mul_nonpos_of_nonpos_of_nonneg (show x ∈ Iic (0 : ℝ) from interior_subset hx)
        (sub_nonneg.mpr (scoreVariance_le p S hp hpn a b hS x))
    exact hm ht le_rfl ht

end Tilt

/-- Gibbs' inequality on a possibly sparse common alphabet. The support
condition prevents the zero convention for log from hiding infinite KL. -/
theorem kl_nonneg_of_support {ι : Type*} [Fintype ι] (q p : ι → ℝ)
    (hq : ∀ i, 0 ≤ q i) (hp : ∀ i, 0 ≤ p i)
    (hqn : ∑ i, q i = 1) (hpn : ∑ i, p i = 1)
    (habs : ∀ i, 0 < q i → 0 < p i) :
    0 ≤ ∑ i, q i * log (q i / p i) := by
  have hs : (∑ i, (q i - p i)) = 0 := by rw [Finset.sum_sub_distrib, hqn, hpn, sub_self]
  rw [← hs]
  refine Finset.sum_le_sum fun i _ => ?_
  rcases (hq i).eq_or_lt with h | h
  · simp [← h, hp i]
  have hi := habs i h
  have hl := mul_le_mul_of_nonneg_left (log_le_sub_one_of_pos (div_pos hi h)) h.le
  rw [mul_sub, mul_div_cancel₀ _ h.ne', mul_one, log_div hi.ne' h.ne'] at hl
  rw [log_div h.ne' hi.ne']
  linarith only [hl]

section Pinning
variable {A : Type*} [Fintype A] [DecidableEq A] {K : ℕ}

/-- Independent base law on the policy streams. -/
def productLaw (p : Fin K → A → ℝ) (i : Fin K → A) : ℝ := ∏ s, p s (i s)

/-- Retain the reference marginal on pinned streams, adapt the others. -/
def pinnedFactors (p : Fin K → A → ℝ) (q : (Fin K → A) → ℝ)
    (pinned : Finset (Fin K)) (s : Fin K) : A → ℝ :=
  if s ∈ pinned then p s else streamMarginal q s

omit [DecidableEq A] in
theorem productLaw_sum (p : Fin K → A → ℝ) (hpn : ∀ s, ∑ a, p s a = 1) :
    ∑ i, productLaw p i = 1 := by
  unfold productLaw
  rw [← Fintype.prod_sum]
  exact Finset.prod_eq_one (fun s _ => hpn s)

omit [Fintype A] [DecidableEq A] in
theorem productLaw_nonneg (p : Fin K → A → ℝ) (hp : ∀ s a, 0 ≤ p s a) (i : Fin K → A) :
    0 ≤ productLaw p i := Finset.prod_nonneg (fun s _ => hp s (i s))

theorem pinned_product_sum (p : Fin K → A → ℝ) (q : (Fin K → A) → ℝ)
    (pinned : Finset (Fin K)) (hpn : ∀ s, ∑ a, p s a = 1) (hqn : ∑ i, q i = 1) :
    ∑ i, productLaw (pinnedFactors p q pinned) i = 1 := by
  apply productLaw_sum
  intro s
  unfold pinnedFactors
  split
  · exact hpn s
  · exact (streamMarginal_sum_eq_total q s).trans hqn

private theorem marginal_nonneg (q : (Fin K → A) → ℝ) (hq : ∀ i, 0 ≤ q i) (s : Fin K) (a : A) :
    0 ≤ streamMarginal q s a := by
  refine Finset.sum_nonneg fun i _ => ?_
  split
  · exact hq i
  · exact le_rfl

private theorem marginal_pos_at (q : (Fin K → A) → ℝ) (hq : ∀ i, 0 ≤ q i)
    (i : Fin K → A) (hi : 0 < q i) (s : Fin K) :
    0 < streamMarginal q s (i s) := by
  unfold streamMarginal
  apply Finset.sum_pos'
  · intro j _
    split
    · exact hq j
    · exact le_rfl
  · exact ⟨i, Finset.mem_univ i, by simpa using hi⟩

private theorem marginal_support (p : Fin K → A → ℝ) (q : (Fin K → A) → ℝ)
    (hp : ∀ s a, 0 ≤ p s a) (hq : ∀ i, 0 ≤ q i)
    (habs : ∀ i, 0 < q i → 0 < productLaw p i) (s : Fin K) (a : A)
    (h : 0 < streamMarginal q s a) : 0 < p s a := by
  have hh (i : Fin K → A) (_ : i ∈ Finset.univ) : 0 ≤ if i s = a then q i else 0 := by
    split
    · exact hq i
    · exact le_rfl
  obtain ⟨i, _, hi⟩ := (Finset.sum_pos_iff_of_nonneg hh).mp h
  split at hi
  next he =>
    have hn : productLaw p i ≠ 0 := (habs i hi).ne'
    have hs : p s (i s) ≠ 0 := Finset.prod_ne_zero_iff.mp hn s (Finset.mem_univ s)
    exact (hp s a).lt_of_ne (by rw [← he]; exact hs.symm)
  next => exact (lt_irrefl _ hi).elim

/-- Product-reference KL chain rule on the supported alphabet, without
requiring all cells or all marginal masses to be strictly positive. -/
theorem product_kl_chain (q : (Fin K → A) → ℝ) (f : Fin K → A → ℝ)
    (hq : ∀ i, 0 ≤ q i) (hf : ∀ s a, 0 < streamMarginal q s a → 0 < f s a) :
    (∑ i, q i * log (q i / productLaw f i)) =
      (∑ i, q i * log (q i / productLaw (streamMarginal q) i)) +
        ∑ s, ∑ a, streamMarginal q s a * log (streamMarginal q s a / f s a) := by
  have reindex (s : Fin K) := sum_mul_proj_eq_sum_streamMarginal q s
    (fun a => log (streamMarginal q s a / f s a))
  simp only [← reindex]
  rw [Finset.sum_comm (s := Finset.univ) (t := Finset.univ) (f := fun s i =>
    q i * log (streamMarginal q s (i s) / f s (i s))), ← Finset.sum_add_distrib]
  refine Finset.sum_congr rfl fun i _ => ?_
  rcases (hq i).eq_or_lt with hi | hi
  · simp [← hi]
  have hm := marginal_pos_at q hq i hi
  have hfi (s : Fin K) := hf s (i s) (hm s)
  have hmprod : 0 < productLaw (streamMarginal q) i := Finset.prod_pos fun s _ => hm s
  have hfprod : 0 < productLaw f i := Finset.prod_pos fun s _ => hfi s
  rw [← Finset.mul_sum, log_div hi.ne' hfprod.ne', log_div hi.ne' hmprod.ne']
  have hsplit : (∑ s, log (streamMarginal q s (i s) / f s (i s))) =
      log (productLaw (streamMarginal q) i) - log (productLaw f i) := by
    unfold productLaw
    rw [Real.log_prod (fun s _ => (hm s).ne'), Real.log_prod (fun s _ => (hfi s).ne'),
        ← Finset.sum_sub_distrib]
    exact Finset.sum_congr rfl fun s _ => log_div (hm s).ne' (hfi s).ne'
  rw [hsplit]
  ring

/-- Adapting any subset of factors can only decrease forward KL. -/
theorem pinned_kl_le_base (p : Fin K → A → ℝ) (q : (Fin K → A) → ℝ)
    (pinned : Finset (Fin K)) (hp : ∀ s a, 0 ≤ p s a) (hpn : ∀ s, ∑ a, p s a = 1)
    (hq : ∀ i, 0 ≤ q i) (hqn : ∑ i, q i = 1)
    (habs : ∀ i, 0 < q i → 0 < productLaw p i) :
    (∑ i, q i * log (q i / productLaw (pinnedFactors p q pinned) i)) ≤
      ∑ i, q i * log (q i / productLaw p i) := by
  have hf := marginal_support p q hp hq habs
  have hr (s : Fin K) (a : A) (h : 0 < streamMarginal q s a) :
      0 < pinnedFactors p q pinned s a := by
    unfold pinnedFactors
    split
    · exact hf s a h
    · exact h
  rw [product_kl_chain q _ hq hr, product_kl_chain q _ hq hf]
  apply add_le_add_right
  refine Finset.sum_le_sum fun s _ => ?_
  unfold pinnedFactors
  split
  · exact le_rfl
  · have hz : (∑ a, streamMarginal q s a * log (streamMarginal q s a / streamMarginal q s a)) = 0 := by
      refine Finset.sum_eq_zero fun a _ => ?_
      by_cases ha : streamMarginal q s a = 0
      · simp [ha]
      · rw [div_self ha, log_one, mul_zero]
    rw [hz]
    exact kl_nonneg_of_support _ _ (marginal_nonneg q hq s) (hp s)
      ((streamMarginal_sum_eq_total q s).trans hqn) (hpn s) (hf s)

variable (p : Fin K → A → ℝ) (S : (Fin K → A) → ℝ)
    (pinned : Finset (Fin K)) (hp : ∀ s a, 0 ≤ p s a)
    (hpn : ∀ s, ∑ a, p s a = 1) (a b : ℝ)
    (hS : ∀ i, 0 < productLaw p i → S i ∈ Icc a b)

/-- Forward KL from a normalized tilted product to the product where
the indicated streams are pinned at their zero-coupling marginals. -/
def tax (t : ℝ) : ℝ :=
  let q := tilt (productLaw p) S t
  ∑ i, q i * log (q i / productLaw (pinnedFactors p q pinned) i)

include hp hpn hS

/-- The global quadratic bound for the actual pinned product. The
per-stream factors may have structural zeros. -/
theorem pinned_product_quadratic (t : ℝ) :
    tax p S pinned t ≤ t^2 * (b - a)^2 / 8 := by
  have hp0 := productLaw_nonneg p hp
  have hn0 := productLaw_sum p hpn
  exact (pinned_kl_le_base p _ pinned hp hpn
      (tilt_nonneg _ S hp0 hn0 t) (tilt_sum _ S hp0 hn0 t)
      (fun i => (tilt_pos_iff _ S hp0 hn0 t i).mp)).trans
    (tilt_kl_le_quadratic _ S hp0 hn0 a b hS t)

/-- Inversion gives a sufficient tolerance window in both directions.
A constant score allows every finite t, without division by zero. -/
theorem pinned_product_tolerance (ε : ℝ) (hε : 0 < ε) (t : ℝ)
    (ht : b = a ∨ (a < b ∧ |t| ≤ √(8 * ε) / (b - a))) :
    tax p S pinned t ≤ ε := by
  apply (pinned_product_quadratic p S pinned hp hpn a b hS t).trans
  rcases ht with h | ⟨h, ht⟩
  · simpa [h] using hε.le
  have hw := sub_pos.mpr h
  have hsq := pow_le_pow_left₀ (mul_nonneg (abs_nonneg t) hw.le)
    ((le_div_iff₀ hw).mp ht) 2
  rw [mul_pow, sq_abs, Real.sq_sqrt (by positivity)] at hsq
  linarith only [hsq]

omit hS in
/-- Choose the actual extrema from the positive-mass states. No range or
support hypothesis beyond nonnegative normalized factors is required. -/
theorem pinned_product_supported_range (t : ℝ) :
    let s := Finset.univ.filter (fun i => 0 < productLaw p i)
    ∃ hs : s.Nonempty, tax p S pinned t ≤
      t^2 * (s.sup' hs S - s.inf' hs S)^2 / 8 := by
  intro s
  have hpos : 0 < ∑ i, productLaw p i := by rw [productLaw_sum p hpn]; exact zero_lt_one
  obtain ⟨i, hi, hi'⟩ := (Finset.sum_pos_iff_of_nonneg (fun i _ => productLaw_nonneg p hp i)).mp hpos
  have hs : s.Nonempty := ⟨i, Finset.mem_filter.mpr ⟨hi, hi'⟩⟩
  refine ⟨hs, pinned_product_quadratic p S pinned hp hpn _ _ ?_ t⟩
  intro j hj
  have hj' : j ∈ s := Finset.mem_filter.mpr ⟨Finset.mem_univ j, hj⟩
  exact ⟨Finset.inf'_le S hj', Finset.le_sup' S hj'⟩

end Pinning
end MathlibProofs.CouplingTax
