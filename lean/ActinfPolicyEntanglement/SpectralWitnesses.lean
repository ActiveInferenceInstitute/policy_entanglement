/- `ActinfPolicyEntanglement.SpectralWitnesses` — boundary witness forms
   for the two spectral / tensor-network claims that are exposed as
   current witness contracts: Proposition 8.2 (Schmidt rank lower-semicontinuous
   in λ) and Theorem 8.3 (sparsity-rank tradeoff for tensor-train coupling).

   Mathlib-free, `sorry`-free, `axiom`-free.  Both results are stated as
   *witness-consuming* boundary forms: the caller (a separate
   MathlibProofs layer importing `Mathlib.Topology.Semicontinuous` and
   `Mathlib.LinearAlgebra.TensorProduct`) supplies the topological /
   tensor-train evidence as a structural witness, and the boundary
   fragment certifies the resulting existence claim by extracting the
   witness fields.

   Numerical realizations live in
   [`src/lean/spectral.py`](../../src/lean/spectral.py) and are exercised
   by [`tests/test_witness_theorems.py`](../../tests/test_witness_theorems.py). -/

import ActinfPolicyEntanglement.Basic
import ActinfPolicyEntanglement.JointDist

namespace ActinfPolicyEntanglement

/-! ## Schmidt rank and lower semicontinuity

For a continuous real matrix family, a nonzero minor stays nonzero
near its base point. This gives a local rank floor. The Float API
below only consumes a window supplied by the caller. It cannot
establish a continuity result on the real line. -/

/-- A mean-field anchor and a local rank floor at each base point. -/
structure LowerSemicontinuousRankWitness (rankCurve : Float → Nat) where
  rank_at_zero : rankCurve 0.0 = 1
  lsc : ∀ lam0 : Float, ∃ delta : Float, 0.0 < delta ∧
          ∀ lam : Float, (lam - lam0).abs < delta → rankCurve lam0 ≤ rankCurve lam

/-- Proposition 8.2 (boundary form). Every attained lower bound
persists on the window provided by the witness. -/
theorem schmidtRank_lowerSemicontinuous_witness
    (rankCurve : Float → Nat)
    (witness : LowerSemicontinuousRankWitness rankCurve) :
    rankCurve 0.0 = 1
      ∧ ∀ (lam0 : Float) (r0 : Nat),
          r0 ≤ rankCurve lam0 →
          ∃ delta : Float, 0.0 < delta ∧
            ∀ lam : Float, (lam - lam0).abs < delta → r0 ≤ rankCurve lam := by
  refine ⟨witness.rank_at_zero, ?_⟩
  intro lam0 r0 h
  obtain ⟨delta, hd, floor_at⟩ := witness.lsc lam0
  exact ⟨delta, hd, fun lam hnear => Nat.le_trans h (floor_at lam hnear)⟩

/-- The mean-field rank-one anchor. -/
theorem lowerSemicontinuousRank_at_zero
    (rankCurve : Float → Nat)
    (witness : LowerSemicontinuousRankWitness rankCurve) :
    rankCurve 0.0 = 1 :=
  witness.rank_at_zero

/-- Instantiate the lower bound at a chosen point. -/
theorem lowerSemicontinuousRank_window
    (rankCurve : Float → Nat)
    (witness : LowerSemicontinuousRankWitness rankCurve)
    (lam0 : Float) (r0 : Nat)
    (hRank : r0 ≤ rankCurve lam0) :
    ∃ delta : Float, 0.0 < delta ∧
      ∀ lam : Float, (lam - lam0).abs < delta → r0 ≤ rankCurve lam :=
  (schmidtRank_lowerSemicontinuous_witness rankCurve witness).2 lam0 r0 hRank

/-! ## Sparsity-rank tradeoff

A train on K streams has K - 1 interior cuts. The caller supplies a
uniform bound for each cut, for example the product of the dimension
bounds of the exponentiated factors crossing it, capped by the size
of the unfolding. A rank bound on the raw score alone is insufficient. -/

/-- Boundary witness for Theorem 8.3. -/
structure SparsityRankEnvelope (K : Nat) where
  /-- The Schmidt rank across cut `k`, as a function of `λ`. -/
  cut_rank : Fin (K - 1) → Float → Nat
  /-- A priori bond-dimension envelope for cut `k`. -/
  bond_bound : Fin (K - 1) → Nat
  /-- The universally-quantified rank-bound envelope. -/
  envelope : ∀ (k : Fin (K - 1)) (lam : Float), cut_rank k lam ≤ bond_bound k

/-- **Theorem 8.3 (boundary witness form)**: a `SparsityRankEnvelope`
witness *is* the existence of a per-cut Schmidt-rank envelope for the
λ-entangled posterior of a tensor-train coupling.  Stock-Lean, zero-
`sorry`.

**Typed-API-contract disclaimer.** Not a stand-alone proof of the
sparsity-rank tradeoff; a typed-API contract.  The per-cut envelope
`cut_rank k λ ≤ bond_bound k` is supplied as a `SparsityRankEnvelope`
field. A proof from the crossing factors and real matrix-rank bounds
remains open in MathlibProofs. -/
theorem sparsityRank_tradeoff_witness (K : Nat)
    (witness : SparsityRankEnvelope K) :
    ∀ (k : Fin (K - 1)) (lam : Float),
      witness.cut_rank k lam ≤ witness.bond_bound k :=
  witness.envelope

/-- Accessor theorem: instantiate the sparsity-rank envelope at one
cut and one coupling value. -/
theorem sparsityRank_envelope_at (K : Nat)
    (witness : SparsityRankEnvelope K)
    (k : Fin (K - 1)) (lam : Float) :
    witness.cut_rank k lam ≤ witness.bond_bound k :=
  witness.envelope k lam

/-- Mean-field corollary: at `λ = 0` every cut rank collapses to `1`
*provided* the caller's envelope respects the rank-`1` mean-field
anchor.  Boundary witness form: the caller supplies the anchor as a
hypothesis. -/
theorem sparsityRank_meanField_at_zero (K : Nat)
    (witness : SparsityRankEnvelope K)
    (hAnchor : ∀ k : Fin (K - 1), witness.cut_rank k 0.0 = 1) :
    ∀ k : Fin (K - 1), witness.cut_rank k 0.0 ≤ 1 := by
  intro k
  rw [hAnchor k]
  exact Nat.le_refl 1

end ActinfPolicyEntanglement
