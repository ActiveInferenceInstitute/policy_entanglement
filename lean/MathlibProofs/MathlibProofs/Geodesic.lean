module
public import MathlibProofs.PolicyEnergy

@[expose] public section

/-!
# Exponential geodesics of finite policy laws

Normalizing a log interpolation between two product laws preserves
factorization. A general coupling has an affine unnormalized log weight
and can introduce dependence.
-/

namespace MathlibProofs.Geodesic

open Real SupportMaxima PolicyEnergy

/-- Exponentiate the affine interpolation of two log weights. -/
noncomputable def logMix (u v t : ℝ) : ℝ := exp ((1 - t) * log u + t * log v)

/-- Exponential geodesics between positive product laws stay in the product
family. Different streams may have different finite alphabets. The endpoint
weights can be unnormalized and the geodesic parameter can be any real. -/
theorem meanField_eFlat {I : Type*} [Fintype I] [DecidableEq I] {A : I → Type*}
    [∀ i, Fintype (A i)] [∀ i, Nonempty (A i)]
    (p r : ∀ i, A i → ℝ) (hp : ∀ i a, 0 < p i a) (hr : ∀ i a, 0 < r i a) (t : ℝ) :
    let w := fun x : ∀ i, A i => logMix (∏ i, p i (x i)) (∏ i, r i (x i)) t
    ∃ m : ∀ i, A i → ℝ, (∀ i a, 0 < m i a) ∧ (∀ i, ∑ a, m i a = 1) ∧
      ∀ x, w x / ∑ y, w y = ∏ i, m i (x i) := by
  intro w
  let f (i : I) (a : A i) := logMix (p i a) (r i a) t
  have hw (x : ∀ i, A i) : w x = ∏ i, f i (x i) := by
    unfold w f logMix
    rw [log_prod (fun i _ => (hp i (x i)).ne'), log_prod (fun i _ => (hr i (x i)).ne'),
      Finset.mul_sum, Finset.mul_sum, ← Finset.sum_add_distrib, exp_sum]
  have hf (i : I) (a : A i) : 0 < f i a := exp_pos _
  have hZ (i : I) : 0 < ∑ a, f i a :=
    Finset.sum_pos (fun a _ => hf i a) Finset.univ_nonempty
  refine ⟨fun i a => f i a / ∑ b, f i b, fun i a => div_pos (hf i a) (hZ i), ?_, ?_⟩
  · intro i
    rw [← Finset.sum_div, div_self (hZ i).ne']
  · intro x
    simp_rw [hw]
    rw [Finset.prod_div_distrib, Fintype.prod_sum]

/-- Restoring the log partition to the normalized Gibbs log posterior
gives the full affine formula, including both habit and preference terms. -/
theorem posterior_log_affine {A : Type*} [Fintype A] {K : ℕ}
    (Ek Gk : Fin K → A → ℝ) (J Kc : (Fin K → A) → ℝ) (gamma : ℝ)
    (hE : ∀ k a, 0 < Ek k a) (hn : ∀ k, (∑ a, Ek k a) = 1)
    (lam : ℝ) (x : Fin K → A) :
    log (posterior Ek Gk J Kc gamma lam x) +
        logPartition Finset.univ (posteriorWeight Ek Gk gamma) (score J Kc gamma) lam =
      (∑ k, log (Ek k (x k))) - gamma * (∑ k, Gk k (x k)) + lam * (J x - gamma * Kc x) := by
  have hb := posteriorWeight_pos Ek Gk gamma hE x
  have hz := posterior_partition_pos Ek Gk J Kc gamma hE hn lam
  rw [posterior, logPartition, log_div (mul_pos hb (exp_pos _)).ne' hz.ne',
    sub_add_cancel, log_mul hb.ne' (exp_ne_zero _), log_exp, posteriorWeight,
    log_mul (priorWeight_pos Ek hE x).ne' (exp_ne_zero _), log_exp,
    priorWeight, log_prod (fun k _ => (hE k (x k)).ne'), score]
  ring

end MathlibProofs.Geodesic
