/- `ActinfPolicyEntanglement.Spectral` — bipartite factorization on Float tables.

   Mathlib-free, `sorry`-free, `axiom`-free. This module exposes the existence
   of a product factorization. The separate `MathlibProofs.Spectral` module
   proves the exact rank and entropy characterizations over the reals.
   Numerical realizations (SVD, tensor-train ranks) live in
   [`src/lean/spectral.py`](../../src/lean/spectral.py). -/

import ActinfPolicyEntanglement.Basic
import ActinfPolicyEntanglement.JointDist

namespace ActinfPolicyEntanglement

/-! ## Bipartite mean-field factorization (K = 2) -/

namespace Bipartite

/-- For `K = 2`, view the joint as a `Float` matrix indexed by
`(π¹, π²)`. -/
abbrev BipartiteJoint (Pol1 Pol2 : Type) : Type :=
  Pol1 → Pol2 → Float

/-- A bipartite joint is *mean-field* iff it factors as
`u(π¹) · v(π²)`. -/
def IsBipartiteMeanField {Pol1 Pol2 : Type}
    (q : BipartiteJoint Pol1 Pol2) : Prop :=
  ∃ (u : Pol1 → Float) (v : Pol2 → Float),
    ∀ π1 π2, q π1 π2 = u π1 * v π2

/-- The mean-field predicate unfolds to the existence of two factors. -/
theorem isBipartiteMeanField_iff_factors {Pol1 Pol2 : Type}
    (q : BipartiteJoint Pol1 Pol2) :
    IsBipartiteMeanField q ↔
      ∃ (u : Pol1 → Float) (v : Pol2 → Float),
        ∀ π1 π2, q π1 π2 = u π1 * v π2 :=
  Iff.rfl

/-- Extract the two factors supplied by the mean-field hypothesis. -/
theorem isBipartiteMeanField_factors {Pol1 Pol2 : Type}
    (q : BipartiteJoint Pol1 Pol2)
    (h : IsBipartiteMeanField q) :
    ∃ (u : Pol1 → Float) (v : Pol2 → Float),
      ∀ π1 π2, q π1 π2 = u π1 * v π2 :=
  (isBipartiteMeanField_iff_factors q).mp h

/-- A supplied factorization establishes the mean-field predicate. -/
theorem factors_isBipartiteMeanField {Pol1 Pol2 : Type}
    (q : BipartiteJoint Pol1 Pol2)
    (witness : ∃ (u : Pol1 → Float) (v : Pol2 → Float),
                  ∀ π1 π2, q π1 π2 = u π1 * v π2) :
    IsBipartiteMeanField q :=
  (isBipartiteMeanField_iff_factors q).mpr witness

/-! ## Schmidt rank and factorization

`MathlibProofs.rank_one_iff_product_marginals` treats unit-mass real tables.
`MathlibProofs.schmidtEntropy_eq_zero_iff_product_marginals` uses the
normalized squared singular values of the same tables. -/

/-- The Float predicate asks only for an outer product. It has no
normalization hypothesis, so even the zero table admits this factorization. -/
def HasSchmidtRankOne {Pol1 Pol2 : Type}
    (q : BipartiteJoint Pol1 Pol2) : Prop :=
  ∃ (u : Pol1 → Float) (v : Pol2 → Float),
    ∀ π1 π2, q π1 π2 = u π1 * v π2

/-- Both Float predicates unfold to the same factorization. -/
theorem schmidtRankOne_iff_isBipartiteMeanField {Pol1 Pol2 : Type}
    (q : BipartiteJoint Pol1 Pol2) :
    HasSchmidtRankOne q ↔ IsBipartiteMeanField q :=
  Iff.rfl

/-- Reuse the mean-field factors as the outer product. -/
theorem isBipartiteMeanField_imp_schmidtRankOne {Pol1 Pol2 : Type}
    (q : BipartiteJoint Pol1 Pol2)
    (h : IsBipartiteMeanField q) :
    HasSchmidtRankOne q :=
  (schmidtRankOne_iff_isBipartiteMeanField q).mpr h

/-- Reuse the outer product as the mean-field factorization. -/
theorem schmidtRankOne_imp_isBipartiteMeanField {Pol1 Pol2 : Type}
    (q : BipartiteJoint Pol1 Pol2)
    (h : HasSchmidtRankOne q) :
    IsBipartiteMeanField q :=
  (schmidtRankOne_iff_isBipartiteMeanField q).mp h

end Bipartite

end ActinfPolicyEntanglement
