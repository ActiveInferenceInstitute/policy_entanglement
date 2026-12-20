module
public import Mathlib.LinearAlgebra.Matrix.Rank
public import Mathlib.Analysis.InnerProductSpace.SingularValues
public import Mathlib.Analysis.Normed.Module.FiniteDimension
public import Mathlib.Analysis.SpecialFunctions.Exp
public import Mathlib.Analysis.SpecialFunctions.Log.Basic
public import Mathlib.Topology.Semicontinuity.Defs

@[expose] public section

/-!
# Exact rank across a policy cut

A cut groups the finite policy coordinates into a row index and a column index.
All ranks are algebraic ranks over the reals. No singular-value tolerance enters.
-/

namespace MathlibProofs

open Filter Topology

variable {I J : Type*} [Fintype I] [Fintype J]

/-! ## Rank, independence and Schmidt entropy -/

/-- Expand the columns in a basis of their span, including the empty basis at rank zero. -/
private theorem rank_expansion (A : Matrix I J ℝ) {r : ℕ} (hr : A.rank = r) :
    ∃ (u : Fin r → I → ℝ) (v : Fin r → J → ℝ), ∀ i j, A i j = ∑ k, u k i * v k j := by
  subst r
  rw [Matrix.rank_eq_finrank_span_cols]
  obtain ⟨u, _, hu, _⟩ :=
    Submodule.exists_fun_fin_finrank_span_eq ℝ (Set.range A.col)
  let r := Module.finrank ℝ (Submodule.span ℝ (Set.range A.col))
  have hex : ∀ j, ∃ c : Fin r → ℝ, ∑ k, c k • u k = A.col j := by
    intro j
    apply (Submodule.mem_span_range_iff_exists_fun ℝ).mp
    rw [hu]
    exact Submodule.subset_span (Set.mem_range_self j)
  choose c hc using hex
  refine ⟨u, fun k j => c j k, fun i j => ?_⟩
  have he := congrFun (hc j) i
  simpa only [Finset.sum_apply, Pi.smul_apply, smul_eq_mul, Matrix.col_apply, mul_comm]
    using he.symm

private theorem rank_pos_of_mass_one (A : Matrix I J ℝ)
    (hmass : ∑ i, ∑ j, A i j = 1) : 0 < A.rank := by
  apply Nat.pos_of_ne_zero
  intro hz
  obtain ⟨u, v, hzero⟩ := rank_expansion A hz
  simp [hzero] at hmass

/-- A normalized real table has exact rank one iff it equals the product of
its row and column marginals. Unit mass alone suffices, so zeros are allowed. -/
theorem rank_one_iff_product_marginals (A : Matrix I J ℝ)
    (hmass : ∑ i, ∑ j, A i j = 1) :
    A.rank = 1 ↔ ∀ i j, A i j = (∑ y, A i y) * ∑ x, A x j := by
  constructor
  · intro hr
    obtain ⟨u, v, h⟩ := rank_expansion A hr
    have huv : ∀ i j, A i j = u 0 i * v 0 j := by
      intro i j
      simpa using h i j
    intro i j
    calc
      A i j = (∑ x, ∑ y, A x y) * A i j := by rw [hmass, one_mul]
      _ = (∑ y, A i y) * ∑ x, A x j := by
        rw [mul_comm (∑ y, A i y), Fintype.sum_mul_sum, Finset.sum_mul]
        refine Finset.sum_congr rfl fun x _ => ?_
        rw [Finset.sum_mul]
        refine Finset.sum_congr rfl fun y _ => ?_
        simp only [huv]
        ring
  · intro h
    have hprod : A = Matrix.vecMulVec (fun i => ∑ y, A i y) (fun j => ∑ x, A x j) := by
      ext i j
      exact h i j
    have hle : A.rank ≤ 1 := by
      conv_lhs => rw [hprod]
      exact Matrix.rank_vecMulVec_le _ _
    exact le_antisymm hle (rank_pos_of_mass_one A hmass)

/-- The rank counts precisely the singular values with nonzero weight. -/
theorem rank_eq_card_singularValues [DecidableEq J] (A : Matrix I J ℝ) :
    A.rank = (Matrix.toEuclideanLin A).singularValues.support.card := by
  rw [LinearMap.card_support_singularValues, Matrix.toEuclideanLin_eq_toLin_orthonormal]
  exact Matrix.rank_eq_finrank_range_toLin _ _ _

/-- Shannon entropy of the normalized squared singular values, in nats.
Only nonzero singular values enter the finite sum. -/
noncomputable def schmidtEntropy [DecidableEq J] (A : Matrix I J ℝ) : ℝ :=
  let σ := (Matrix.toEuclideanLin A).singularValues
  let mass := ∑ k ∈ σ.support, σ k ^ 2
  ∑ k ∈ σ.support, -(σ k ^ 2 / mass) * Real.log (σ k ^ 2 / mass)

private theorem entropy_zero_iff_card_one (s : Finset ℕ) (w : ℕ → ℝ) (hs : s.Nonempty)
    (hp : ∀ i ∈ s, 0 < w i) :
    (∑ i ∈ s, -(w i / ∑ j ∈ s, w j) * Real.log (w i / ∑ j ∈ s, w j)) = 0 ↔
      s.card = 1 := by
  constructor
  · intro hz
    by_contra hc
    have hcard := Finset.card_pos.mpr hs
    refine (ne_of_gt (Finset.sum_pos ?_ hs)) hz
    intro i hi
    have hrest : (s.erase i).Nonempty := by
      rw [← Finset.card_pos, Finset.card_erase_of_mem hi]
      omega
    have hlt : w i < ∑ j ∈ s, w j := by
      rw [← Finset.sum_erase_add _ _ hi]
      exact lt_add_of_pos_left _ (Finset.sum_pos
        (fun j hj => hp j (Finset.mem_of_mem_erase hj)) hrest)
    have hsum := (hp i hi).trans hlt
    have hpi := div_pos (hp i hi) hsum
    exact mul_pos_of_neg_of_neg (neg_neg_of_pos hpi)
      (Real.log_neg hpi ((div_lt_one hsum).mpr hlt))
  · intro hc
    obtain ⟨i, rfl⟩ := Finset.card_eq_one.mp hc
    simp [div_self (hp i (Finset.mem_singleton_self i)).ne']

/-- For a unit-mass table, zero Schmidt entropy characterizes independence. -/
theorem schmidtEntropy_eq_zero_iff_product_marginals [DecidableEq J] (A : Matrix I J ℝ)
    (hmass : ∑ i, ∑ j, A i j = 1) :
    schmidtEntropy A = 0 ↔ ∀ i j, A i j = (∑ y, A i y) * ∑ x, A x j := by
  have hr := rank_pos_of_mass_one A hmass
  rw [← rank_one_iff_product_marginals A hmass, rank_eq_card_singularValues]
  rw [rank_eq_card_singularValues] at hr
  let σ := (Matrix.toEuclideanLin A).singularValues
  exact entropy_zero_iff_card_one σ.support (fun k => σ k ^ 2) (Finset.card_pos.mp hr)
    (fun _ hk => sq_pos_of_ne_zero (Finsupp.mem_support_iff.mp hk))

/-! ## Stability under changes in coupling -/

/-- A maximal independent family of columns stays independent locally. -/
theorem rank_eventually_ge {X : Type*} [TopologicalSpace X] (M : X → Matrix I J ℝ)
    (hM : ∀ i j, Continuous fun x => M x i j) (x : X) :
    ∀ᶠ y in 𝓝 x, (M x).rank ≤ (M y).rank := by
  simp only [Matrix.rank_eq_finrank_span_cols]
  obtain ⟨u, hu, _, hli⟩ :=
    Submodule.exists_fun_fin_finrank_span_eq ℝ (Set.range (M x).col)
  choose c hc using hu
  let cols := fun y k => (M y).col (c k)
  have hcols : Continuous cols :=
    continuous_pi fun k => continuous_pi fun i => hM i (c k)
  have hbase : cols x = u := funext hc
  have hind : LinearIndependent ℝ (cols x) := hbase.symm ▸ hli
  filter_upwards [(hcols.tendsto x).eventually hind.eventually] with y hy
  have hsub : Set.range (cols y) ⊆ Set.range (M y).col := by
    rintro _ ⟨k, rfl⟩
    exact ⟨c k, rfl⟩
  have hle := Submodule.finrank_mono (Submodule.span_mono (R := ℝ) hsub)
  rwa [finrank_span_eq_card hy, Fintype.card_fin] at hle

/-- Lower semicontinuity of exact matrix rank for entrywise continuous families. -/
theorem schmidtRank_lowerSemicontinuous {X : Type*} [TopologicalSpace X]
    (M : X → Matrix I J ℝ) (hM : ∀ i j, Continuous fun x => M x i j) :
    LowerSemicontinuous (fun x => (M x).rank) := by
  intro x r hr
  exact (rank_eventually_ge M hM x).mono fun _ h => hr.trans_le h

/-- Exponentially tilted product law on a finite cut, normalized by its partition sum. -/
noncomputable def tiltedCutPosterior (a : I → ℝ) (b : J → ℝ) (S : Matrix I J ℝ)
    (lam : ℝ) : Matrix I J ℝ :=
  Matrix.of fun i j => a i * b j * Real.exp (lam * S i j) /
    (∑ x, ∑ y, a x * b y * Real.exp (lam * S x y))

/-- The zero-coupling rank is one and the exact rank stays above its local floor.
Zeros in the initial marginals are allowed. -/
theorem tiltedCutPosterior_rank (a : I → ℝ) (b : J → ℝ) (S : Matrix I J ℝ)
    (ha : ∀ i, 0 ≤ a i) (hb : ∀ j, 0 ≤ b j)
    (hsa : ∑ i, a i = 1) (hsb : ∑ j, b j = 1) :
    (tiltedCutPosterior a b S 0).rank = 1 ∧
      LowerSemicontinuous (fun lam => (tiltedCutPosterior a b S lam).rank) := by
  constructor
  · have he : ∀ i j, tiltedCutPosterior a b S 0 i j = a i * b j := by
      intro i j
      simp [tiltedCutPosterior, ← Finset.mul_sum, hsa, hsb]
    have hmass : ∑ i, ∑ j, tiltedCutPosterior a b S 0 i j = 1 := by
      simp [he, ← Finset.mul_sum, hsa, hsb]
    apply (rank_one_iff_product_marginals _ hmass).mpr
    intro i j
    simp [he, ← Finset.mul_sum, ← Finset.sum_mul, hsa, hsb]
  · apply schmidtRank_lowerSemicontinuous
    intro i j
    have hc : ∀ x y, Continuous (fun lam : ℝ => a x * b y * Real.exp (lam * S x y)) :=
      fun _ _ => continuous_const.mul (continuous_id.mul continuous_const).rexp
    refine (hc i j).div (continuous_finsetSum _ fun x _ =>
      continuous_finsetSum _ fun y _ => hc x y) ?_
    intro lam
    obtain ⟨x, hx, hax⟩ := (Finset.sum_pos_iff_of_nonneg (s := Finset.univ) (f := a)
      (fun k _ => ha k)).mp (by rw [hsa]; exact zero_lt_one)
    obtain ⟨y, hy, hby⟩ := (Finset.sum_pos_iff_of_nonneg (s := Finset.univ) (f := b)
      (fun k _ => hb k)).mp (by rw [hsb]; exact zero_lt_one)
    have hn : ∀ m n, 0 ≤ a m * b n * Real.exp (lam * S m n) :=
      fun m n => mul_nonneg (mul_nonneg (ha m) (hb n)) (Real.exp_pos _).le
    exact (Finset.sum_pos' (fun m _ => Finset.sum_nonneg fun n _ => hn m n)
      ⟨x, hx, Finset.sum_pos' (fun n _ => hn x n)
        ⟨y, hy, mul_pos (mul_pos hax hby) (Real.exp_pos _)⟩⟩).ne'

/-! ## Crossing factors and rank envelopes -/

/-- Pairing the terms of two rank expansions bounds the rank of an entrywise product. -/
theorem rank_entrywise_mul_le (A B : Matrix I J ℝ) :
    (Matrix.of fun i j => A i j * B i j).rank ≤ A.rank * B.rank := by
  obtain ⟨u, v, hu⟩ := rank_expansion A rfl
  obtain ⟨w, z, hw⟩ := rank_expansion B rfl
  let L : Matrix I (Fin A.rank × Fin B.rank) ℝ :=
    Matrix.of fun i p => u p.1 i * w p.2 i
  let R : Matrix (Fin A.rank × Fin B.rank) J ℝ :=
    Matrix.of fun p j => v p.1 j * z p.2 j
  have h : (Matrix.of fun i j => A i j * B i j) = L * R := by
    ext i j
    simp only [Matrix.of_apply, hu, hw, Matrix.mul_apply, Fintype.sum_prod_type,
      Fintype.sum_mul_sum, L, R]
    refine Finset.sum_congr rfl fun k _ => Finset.sum_congr rfl fun l _ => ?_
    ring
  rw [h]
  exact (Matrix.rank_mul_le_left L R).trans (L.rank_le_card_width.trans (by simp))

/-- A cut with arbitrary one-sided weights and finitely many crossing factors.
An empty set of crossings gives rank at most one. -/
theorem rank_crossing_factors_le {E : Type*} (a : I → ℝ) (b : J → ℝ)
    (F : E → Matrix I J ℝ) (s : Finset E) :
    (Matrix.of fun i j => a i * b j * ∏ e ∈ s, F e i j).rank ≤ ∏ e ∈ s, (F e).rank := by
  classical
  induction s using Finset.induction_on with
  | empty =>
    simp only [Finset.prod_empty, mul_one]
    exact Matrix.rank_vecMulVec_le a b
  | @insert e s he ih =>
    let A := Matrix.of fun i j => a i * b j * ∏ f ∈ s, F f i j
    have h : (Matrix.of fun i j => a i * b j * ∏ f ∈ insert e s, F f i j) =
        Matrix.of fun i j => F e i j * A i j := by
      ext i j
      simp only [Matrix.of_apply, Finset.prod_insert he, A]
      ring
    rw [h, Finset.prod_insert he]
    exact (rank_entrywise_mul_le (F e) A).trans (Nat.mul_le_mul_left _ ih)

/-- A normalized exponential tilt across a cut has rank bounded by the product
of the ranks of its exponentiated crossing factors and by both cut dimensions.
The bound holds for every scalar denominator, in particular its partition sum. -/
theorem sparsityRank_tradeoff {E : Type*} (a : I → ℝ) (b : J → ℝ)
    (score : E → Matrix I J ℝ) (s : Finset E) (lam Z : ℝ) :
    (Matrix.of fun i j => a i * b j * Real.exp (lam * ∑ e ∈ s, score e i j) / Z).rank ≤
      min (min (Fintype.card I) (Fintype.card J))
        (∏ e ∈ s, (Matrix.of fun i j => Real.exp (lam * score e i j)).rank) := by
  refine le_min (le_min (Matrix.rank_le_card_height _) (Matrix.rank_le_card_width _)) ?_
  let F (e : E) := Matrix.of fun i j => Real.exp (lam * score e i j)
  have h : (Matrix.of fun i j => a i * b j * Real.exp (lam * ∑ e ∈ s, score e i j) / Z) =
      Matrix.of fun i j => (a i / Z) * b j * ∏ e ∈ s, F e i j := by
    ext i j
    simp only [Matrix.of_apply, F, Finset.mul_sum, Real.exp_sum]
    ring
  rw [h]
  exact rank_crossing_factors_le (fun i => a i / Z) b F s

/-- A uniform dimension envelope from local factor scopes. The maps restrict
a full policy assignment to the coordinates seen by each crossing factor.
They may repeat rows or columns. No rank bound on a raw score is assumed. -/
theorem sparsityRank_scope_bound {E : Type*} {U V : E → Type*}
    [∀ e, Fintype (U e)] [∀ e, Fintype (V e)]
    (a : I → ℝ) (b : J → ℝ)
    (row : ∀ e, I → U e) (col : ∀ e, J → V e)
    (score : ∀ e, Matrix (U e) (V e) ℝ) (s : Finset E) (lam Z : ℝ) :
    (Matrix.of fun i j =>
      a i * b j * Real.exp (lam * ∑ e ∈ s, score e (row e i) (col e j)) / Z).rank ≤
      min (min (Fintype.card I) (Fintype.card J))
        (∏ e ∈ s, min (Fintype.card (U e)) (Fintype.card (V e))) := by
  let M (e : E) := (score e).submatrix (row e) (col e)
  refine (sparsityRank_tradeoff a b M s lam Z).trans (min_le_min le_rfl ?_)
  refine Finset.prod_le_prod₀ (fun _ _ => Nat.zero_le _) fun e _ => ?_
  let F : Matrix (U e) (V e) ℝ := Matrix.of fun u v => Real.exp (lam * score e u v)
  exact (F.rank_submatrix_le (row e) (col e)).trans
    (le_min F.rank_le_card_height F.rank_le_card_width)

end MathlibProofs
