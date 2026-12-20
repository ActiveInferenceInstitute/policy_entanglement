# Spectral witnesses

The [spectral section](../manuscript/2G_spectral.md) and
[tensor-train appendix](../manuscript/S04_tensor_train_inference_algorithm.md)
give the mathematical arguments. The [Lean module](../../lean/ActinfPolicyEntanglement/SpectralWitnesses.lean)
packages their hypotheses. Both registry rows retain witness status.

## Proposition 8.2 · Lower semicontinuity

A nonzero minor persists locally, so the exact rank at a point is a
**lower** bound on nearby ranks. The binary Ising example has rank one
at zero and rank two at every positive coupling. This rules out an
upper bound of one in any neighborhood of zero.

`LowerSemicontinuousRankWitness` supplies the anchor at zero and a
window for each base point. The theorem uses transitivity to propagate
any weaker lower bound. A window on Float inputs does not prove the
real-valued result. Code using the former upper-bound witness must
change the inequality and supply the new `lsc` field.

```lean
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
```

## Theorem 8.3 · Crossing factors

`SparsityRankEnvelope K` indexes the interior cuts by `Fin (K - 1)`.
Each bound must hold uniformly in the coupling. The product of
dimension bounds of the exponentiated factors spanning a cut supplies
one such envelope. A cut with no crossing factors has rank one.

```lean
theorem sparsityRank_tradeoff_witness (K : Nat)
    (witness : SparsityRankEnvelope K) :
    ∀ (k : Fin (K - 1)) (lam : Float),
      witness.cut_rank k lam ≤ witness.bond_bound k :=
  witness.envelope
```

## Numerical checks

The [spectral module](../../src/lean/spectral.py) computes numerical ranks
using a singular-value threshold. The [tests](../../tests/test_spectral.py)
check a rank-one score whose exponential has full rank, and compare
structural bounds with computed ranks for different stream orderings.
These examples illustrate the claims at finite precision. The matrix
arguments remain open for formal verification in the separate Mathlib layer.
