/- Mathlib-free boundary contracts for a caller's floating-point curve.
   The real identities and their variance hypotheses live in the separate
   MathlibProofs.Curvature and MathlibProofs.PolicyEnergy modules. -/

import ActinfPolicyEntanglement.Coupling

namespace ActinfPolicyEntanglement

/-! ## Conditional convexity

The exact free energy is a difference of log partitions. Its curvature
is the prior variance of J minus the posterior variance of J − γ K_c.
Convexity on an interval requires a nonnegative difference throughout
that interval. A proof over the reals does not establish an inequality
between rounded evaluations. -/

/-- A convexity certificate for a particular curve on a finite window.
The caller supplies both the window and the inequality for all pairs of
endpoints in it, including the limiting weights zero and one. -/
structure FreeEnergyConvexityWitness (F_curve : Float → Float) where
  upper : Float
  upper_pos : 0.0 < upper
  upper_finite : upper.isFinite = true
  finite : ∀ lam : Float, 0.0 ≤ lam → lam ≤ upper → (F_curve lam).isFinite = true
  F_at_zero : Float
  at_zero : F_curve 0.0 = F_at_zero
  convex : ∀ lam1 lam2 t : Float,
    0.0 ≤ lam1 → lam1 ≤ upper → 0.0 ≤ lam2 → lam2 ≤ upper →
    0.0 ≤ t → t ≤ 1.0 →
    F_curve (t * lam1 + (1.0 - t) * lam2)
      ≤ t * F_curve lam1 + (1.0 - t) * F_curve lam2

/-- Extract the supplied convexity comparison and zero value. The separate
algebraic identity at zero holds for every coupling and does not identify
the supplied curve with a particular variational objective. -/
theorem freeEnergy_convex_in_lam_witness {α : Type} [CommScalar α]
    {K Pol}
    (F_curve : Float → Float)
    (J K_c : CouplingPotential α K Pol) (gamma : α)
    (witness : FreeEnergyConvexityWitness F_curve) :
    F_curve 0.0 = witness.F_at_zero
      ∧ (∀ lam1 lam2 t : Float,
          0.0 ≤ lam1 → lam1 ≤ witness.upper → 0.0 ≤ lam2 → lam2 ≤ witness.upper →
          0.0 ≤ t → t ≤ 1.0 →
          F_curve (t * lam1 + (1.0 - t) * lam2)
            ≤ t * F_curve lam1 + (1.0 - t) * F_curve lam2)
      ∧ (∀ π : PolicySpace K Pol, couplingLogWeight J K_c gamma 0 π = 0) :=
  ⟨witness.at_zero, witness.convex, couplingLogWeight_at_zero J K_c gamma⟩

/-! ## Local concavity and an upper bound at zero

For the exact real objective, a strictly larger posterior variance at
zero gives strict concavity on a right neighborhood and a negative
quadratic Taylor coefficient. A polynomial upper bound by itself does
not imply concavity. The floating-point contract therefore asks for
the chord inequality independently of the polynomial estimate. -/

/-- Weak concavity and a one-sided polynomial envelope for the same curve
and window. The coefficients are supplied data, without derivative claims. -/
structure LocalConcavityAtZero (F_curve : Float → Float) where
  a0 : Float
  a1 : Float
  a2 : Float
  C : Float
  eps : Float
  eps_pos : 0.0 < eps
  eps_finite : eps.isFinite = true
  finite : ∀ lam : Float, 0.0 ≤ lam → lam ≤ eps → (F_curve lam).isFinite = true
  coeffs_finite : a0.isFinite = true ∧ a1.isFinite = true ∧
    a2.isFinite = true ∧ C.isFinite = true
  at_zero : F_curve 0.0 = a0
  a2_nonpos : a2 ≤ 0.0
  C_nonneg : 0.0 ≤ C
  bound : ∀ lam : Float, 0.0 ≤ lam → lam ≤ eps →
    F_curve lam ≤ a0 + a1 * lam + a2 * lam * lam + C * lam * lam * lam
  concave : ∀ lam1 lam2 t : Float,
    0.0 ≤ lam1 → lam1 ≤ eps → 0.0 ≤ lam2 → lam2 ≤ eps →
    0.0 ≤ t → t ≤ 1.0 →
    t * F_curve lam1 + (1.0 - t) * F_curve lam2
      ≤ F_curve (t * lam1 + (1.0 - t) * lam2)

/-- Extract the two supplied inequalities, the coefficient conditions,
and the independent coupling identity at zero. -/
theorem freeEnergy_localConcavity_at_zero_witness {α : Type} [CommScalar α]
    {K Pol}
    (F_curve : Float → Float)
    (J K_c : CouplingPotential α K Pol) (gamma : α)
    (witness : LocalConcavityAtZero F_curve) :
    F_curve 0.0 = witness.a0
      ∧ witness.a2 ≤ 0.0
      ∧ 0.0 ≤ witness.C
      ∧ 0.0 < witness.eps
      ∧ (∀ lam : Float, 0.0 ≤ lam → lam ≤ witness.eps →
          F_curve lam ≤ witness.a0 + witness.a1 * lam +
            witness.a2 * lam * lam + witness.C * lam * lam * lam)
      ∧ (∀ lam1 lam2 t : Float,
          0.0 ≤ lam1 → lam1 ≤ witness.eps → 0.0 ≤ lam2 → lam2 ≤ witness.eps →
          0.0 ≤ t → t ≤ 1.0 →
          t * F_curve lam1 + (1.0 - t) * F_curve lam2
            ≤ F_curve (t * lam1 + (1.0 - t) * lam2))
      ∧ (∀ π : PolicySpace K Pol, couplingLogWeight J K_c gamma 0 π = 0) :=
  ⟨witness.at_zero, witness.a2_nonpos, witness.C_nonneg, witness.eps_pos,
   witness.bound, witness.concave, couplingLogWeight_at_zero J K_c gamma⟩

end ActinfPolicyEntanglement
