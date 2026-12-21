module
public import MathlibProofs.FiniteKL
public import MathlibProofs.Curvature

@[expose] public section

/-!
# Policy free energy at the Gibbs posterior

The entangled prior tilts the product of stream priors by the habit score.
The policy posterior also includes the stream costs and the preference
coupling. The two normalizers therefore have different base weights and
different sufficient statistics.
-/

open Real Set SupportMaxima
noncomputable section
namespace MathlibProofs.PolicyEnergy

variable {A : Type*} {K : ℕ}
  (Ek Gk : Fin K → A → ℝ) (J Kc : (Fin K → A) → ℝ) (gamma : ℝ)

/-- Product of the policy priors. -/
def priorWeight (p : Fin K → A) := ∏ k, Ek k (p k)

/-- The fixed stream costs shift the posterior base measure. -/
def posteriorWeight (p : Fin K → A) :=
  priorWeight Ek p * exp (-gamma * ∑ k, Gk k (p k))

/-- The preference coupling affects the posterior tilt. -/
def score (p : Fin K → A) := J p - gamma * Kc p

local notation "W" => priorWeight Ek
local notation "B" => posteriorWeight Ek Gk gamma
local notation "S" => score J Kc gamma

theorem priorWeight_pos (hE : ∀ k a, 0 < Ek k a) (p : Fin K → A) : 0 < W p :=
  Finset.prod_pos (fun k _ => hE k (p k))

theorem posteriorWeight_pos (hE : ∀ k a, 0 < Ek k a) (p : Fin K → A) : 0 < B p :=
  mul_pos (priorWeight_pos Ek hE p) (exp_pos _)

variable [Fintype A] (hE : ∀ k a, 0 < Ek k a) (hn : ∀ k, (∑ a, Ek k a) = 1)

local notation "P" => (Finset.univ : Finset (Fin K → A))

/-- Normalized posterior with both stream costs and preference coupling. -/
def posterior (x : ℝ) (p : Fin K → A) : ℝ :=
  B p * exp (x * S p) / partition P B S x

local notation "q" => posterior Ek Gk J Kc gamma
local notation "F" => (fun x => fullFreeEnergyReal (q x) Ek Gk J Kc gamma x)
local notation "Lₚ" => FiniteCriterion.energy P W J P B S

include hE hn

theorem posterior_partition_pos (x : ℝ) : 0 < partition P B S x := by
  have := policySpace_nonempty Ek hn
  exact partition_pos P Finset.univ_nonempty B S (fun p _ => posteriorWeight_pos Ek Gk gamma hE p) x

theorem posterior_pos (x : ℝ) (p : Fin K → A) : 0 < q x p :=
  div_pos (mul_pos (posteriorWeight_pos Ek Gk gamma hE p) (exp_pos _))
    (posterior_partition_pos Ek Gk J Kc gamma hE hn x)

theorem posterior_normalized (x : ℝ) : (∑ p, q x p) = 1 := by
  unfold posterior
  rw [← Finset.sum_div]
  exact div_self (posterior_partition_pos Ek Gk J Kc gamma hE hn x).ne'

/-- All policy-dependent terms cancel pointwise against the log posterior. -/
theorem log_posterior_sub_logPrior (x : ℝ) (p : Fin K → A) :
    log (q x p) - logPrior Ek J x p =
      Lₚ x - gamma * (∑ k, Gk k (p k)) - gamma * x * Kc p := by
  have hb := posteriorWeight_pos Ek Gk gamma hE p
  have hp := posterior_partition_pos Ek Gk J Kc gamma hE hn x
  rw [posterior, log_div (mul_pos hb (exp_pos _)).ne' hp.ne',
    log_mul hb.ne' (exp_ne_zero _), log_exp, posteriorWeight,
    log_mul (priorWeight_pos Ek hE p).ne' (exp_ne_zero _), log_exp, priorWeight,
    log_prod (fun k _ => (hE k (p k)).ne'), logPrior, FiniteCriterion.energy]
  have hZ : logPartition P W J x = logZE Ek J x := rfl
  rw [hZ, logPartition, score]
  ring

/-- The full variational objective at the posterior is exactly the
difference of the prior and posterior log partitions, as functions. -/
theorem freeEnergy_eq_logPartition_difference : F = Lₚ := by
  funext x
  have hq := posterior_normalized Ek Gk J Kc gamma hE hn x
  have hlog := log_posterior_sub_logPrior Ek Gk J Kc gamma hE hn x
  calc
    fullFreeEnergyReal (q x) Ek Gk J Kc gamma x =
        ∑ p, (gamma * (q x p * (∑ k, Gk k (p k))) +
          gamma * x * (q x p * Kc p) + q x p * (log (q x p) - logPrior Ek J x p)) := by
      rw [Finset.sum_add_distrib, Finset.sum_add_distrib,
        ← Finset.mul_sum, ← Finset.mul_sum]
      rfl
    _ = ∑ p, q x p * Lₚ x := by
      refine Finset.sum_congr rfl ?_
      intro p _
      rw [hlog p]
      ring
    _ = Lₚ x := by rw [← Finset.sum_mul, hq, one_mul]

/-- The slope uses two means, with the stream costs only in the second. -/
theorem freeEnergy_derivative (x : ℝ) :
    deriv F x = mean P W J x - mean P B S x := by
  have := policySpace_nonempty Ek hn
  rw [freeEnergy_eq_logPartition_difference Ek Gk J Kc gamma hE hn]
  exact (hasDerivAt_logPartition_sub P Finset.univ_nonempty W J
    (fun p _ => priorWeight_pos Ek hE p) P Finset.univ_nonempty B S
    (fun p _ => posteriorWeight_pos Ek Gk gamma hE p) x).deriv

/-- The variances are taken under the normalized entangled prior and
the full policy posterior respectively. -/
theorem freeEnergy_second_derivative (x : ℝ) :
    deriv (deriv F) x =
      Curvature.tiltedVariance P W J x - Curvature.tiltedVariance P B S x := by
  have := policySpace_nonempty Ek hn
  rw [freeEnergy_eq_logPartition_difference Ek Gk J Kc gamma hE hn]
  exact Curvature.energy_second_derivative P Finset.univ_nonempty W J
    (fun p _ => priorWeight_pos Ek hE p) P Finset.univ_nonempty B S
    (fun p _ => posteriorWeight_pos Ek Gk gamma hE p) x

/-- Conditional convexity for the policy-specific variational energy,
including any endpoints of the nondegenerate interval. -/
theorem freeEnergy_convexOn_iff_variance {D : Set ℝ}
    (hD : Convex ℝ D) (hsize : D.Nontrivial) :
    ConvexOn ℝ D F ↔ ∀ x ∈ D,
      Curvature.tiltedVariance P B S x ≤ Curvature.tiltedVariance P W J x := by
  have := policySpace_nonempty Ek hn
  rw [freeEnergy_eq_logPartition_difference Ek Gk J Kc gamma hE hn]
  exact Curvature.convexOn_iff_variance P Finset.univ_nonempty W J
    (fun p _ => priorWeight_pos Ek hE p) P Finset.univ_nonempty B S
    (fun p _ => posteriorWeight_pos Ek Gk gamma hE p) hD hsize

/-- A strict excess of the posterior variance at zero gives local strict
concavity for the policy objective, independent of its initial slope. -/
theorem freeEnergy_strictConcaveOn_near_zero
    (h : Curvature.tiltedVariance P W J 0 < Curvature.tiltedVariance P B S 0) :
    ∃ ε : ℝ, 0 < ε ∧ StrictConcaveOn ℝ (Icc 0 ε) F := by
  have := policySpace_nonempty Ek hn
  rw [freeEnergy_eq_logPartition_difference Ek Gk J Kc gamma hE hn]
  exact Curvature.strictConcaveOn_near_zero P Finset.univ_nonempty W J
    (fun p _ => priorWeight_pos Ek hE p) P Finset.univ_nonempty B S
    (fun p _ => posteriorWeight_pos Ek Gk gamma hE p) h

/-- The stream decomposition applies to the full Gibbs posterior. -/
theorem posterior_decomposition [DecidableEq A] (x : ℝ) :
    let m := fun i : Fin K → A => ∏ k, streamMarginal (q x) k (i k)
    fullFreeEnergyReal (q x) Ek Gk J Kc gamma x =
      (∑ k, streamFreeEnergyReal (q x) Ek Gk gamma k)
        + gamma * x * (∑ p, q x p * Kc p) + logZE Ek J x
        - x * (∑ p, q x p * J p) + (∑ p, q x p * log (q x p / m p)) :=
  free_energy_decomposition_at (q x) Ek Gk J Kc gamma x
    (posterior_pos Ek Gk J Kc gamma hE hn x)
    (posterior_normalized Ek Gk J Kc gamma hE hn x)

/-- With both costs zero, the posterior and prior log partitions coincide
at every coupling, even for a nonconstant habit score. -/
theorem zero_cost_energy (x : ℝ) :
    fullFreeEnergyReal (posterior Ek 0 J 0 gamma x) Ek 0 J 0 gamma x = 0 := by
  have h := congrFun (freeEnergy_eq_logPartition_difference Ek 0 J 0 gamma hE hn) x
  simpa [FiniteCriterion.energy, logPartition, partition, posteriorWeight, score] using h

/-- Compare two rational observations with the exact zero-cost objective.
The discrepancy between the observations has its own hypothesis. The
bounds concern the supplied values, independently of how they were computed. -/
theorem zero_cost_residual (x : ℝ) (L R : ℚ)
    (hsize : max |L| |R| ≤ 1 / 10 ^ 9) (hdiff : |L - R| ≤ 1 / 10 ^ 9) :
    let energy := fullFreeEnergyReal (posterior Ek 0 J 0 gamma x) Ek 0 J 0 gamma x
    |(L : ℝ) - energy| ≤ 1 / 10 ^ 9 ∧ |(R : ℝ) - energy| ≤ 1 / 10 ^ 9 ∧
      |(L : ℝ) - (R : ℝ)| ≤ 1 / 10 ^ 9 := by
  dsimp only
  rw [zero_cost_energy Ek J gamma hE hn x, sub_zero, sub_zero]
  obtain ⟨hL, hR⟩ := max_le_iff.mp hsize
  rw [← Rat.cast_le (K := ℝ)] at hL hR hdiff
  push_cast at hL hR hdiff
  exact ⟨hL, hR, hdiff⟩

/-- A permutation of the policy tuples preserves the prior weights. If
the cost-adjusted exponent differs from its permuted prior counterpart
by the constant c, the two partition sums differ by a factor exp(-c).
The total cost itself need not be constant. -/
theorem permuted_energy (x c : ℝ) (e : (Fin K → A) ≃ (Fin K → A))
    (hw : ∀ p, W p = W (e p))
    (hs : ∀ p, -gamma * (∑ k, Gk k (p k)) + x * S p = x * J (e p) - c) :
    fullFreeEnergyReal (q x) Ek Gk J Kc gamma x = c := by
  have hpost : partition P B S x = exp (-c) * partition P W J x := by
    unfold partition
    rw [Finset.mul_sum, ← Equiv.sum_comp e (fun p => exp (-c) * (W p * exp (x * J p)))]
    apply Finset.sum_congr rfl
    intro p _
    rw [posteriorWeight, hw p, mul_assoc, ← exp_add, hs p, sub_eq_add_neg, exp_add]
    ring
  have := policySpace_nonempty Ek hn
  have hp := partition_pos P Finset.univ_nonempty W J (fun p _ => priorWeight_pos Ek hE p) x
  have h := congrFun (freeEnergy_eq_logPartition_difference Ek Gk J Kc gamma hE hn) x
  change fullFreeEnergyReal (q x) Ek Gk J Kc gamma x = Lₚ x at h
  rw [h, FiniteCriterion.energy, logPartition, logPartition, hpost,
    log_mul (exp_ne_zero _) hp.ne', log_exp]
  ring

/-- A two-stream law with nonuniform weights and asymmetric off-diagonal scores. -/
def costPrior (_ a : Fin 2) : ℝ := if a = 0 then 1 / 4 else 3 / 4
def streamCost (_ a : Fin 2) : ℝ := if a = 0 then 1 / 8 else 1 / 4
def costHabit (p : Fin 2 → Fin 2) : ℝ :=
  if p 0 = p 1 then 1 / 2 else if p 0 = 0 then 1 / 8 else -1 / 8
def preferenceCost (p : Fin 2 → Fin 2) : ℝ :=
  if p 0 = 0 then (if p 1 = 0 then 3 / 32 else 7 / 64)
  else if p 1 = 0 then 3 / 64 else 1 / 16

def exchange : (Fin 2 → Fin 2) ≃ (Fin 2 → Fin 2) where
  toFun p k := p (Equiv.swap 0 1 k)
  invFun p k := p (Equiv.swap 0 1 k)
  left_inv p := by funext k; simp
  right_inv p := by funext k; simp

omit hE hn in
/-- Positive stream and preference costs give three distinct total costs.
At the selected coupling and precision the exact energy is eight. -/
theorem nonzero_cost_energy :
    fullFreeEnergyReal (posterior costPrior streamCost costHabit preferenceCost 8 8)
      costPrior streamCost costHabit preferenceCost 8 8 = 8 := by
  apply permuted_energy costPrior streamCost costHabit preferenceCost 8
    (by intro k a; unfold costPrior; split <;> norm_num)
    (by intro k; norm_num [Fin.sum_univ_two, costPrior]) 8 8 exchange
  · intro p
    simp [priorWeight, Fin.prod_univ_two, costPrior, exchange, mul_comm]
  · intro p
    have cases2 (i : Fin 2) : i = 0 ∨ i = 1 := by omega
    rcases cases2 (p 0) with h | h <;> rcases cases2 (p 1) with h' | h' <;>
      norm_num [Fin.sum_univ_two, streamCost, score, costHabit, preferenceCost, exchange, h, h']

end MathlibProofs.PolicyEnergy
