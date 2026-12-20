# Part III — Formal Verification {-}

Verification in this manuscript is layered: the manuscript's central
analytical identity is machine-checked in $\mathbb{R}$ by a
Mathlib4-backed Lean package; an independent stock-Lean [[VAR:lean_toolchain_version]]
boundary fragment ships the same theorem surface as a typed API so
downstream callers and the Python computational layer commit to a
specific decomposition shape; and a numerical companion in
`src/lean/` evaluates the numerical examples on finite ensembles to
floating-point tolerance. "Machine-checked" means exactly that:
Lean's kernel has type-checked the proof object, `#print axioms`
has been inspected on the relevant declarations, and only the three
foundational axioms of Lean itself (`propext`, `Classical.choice`,
`Quot.sound`) remain.

## What is proved {-}

The proof of [[THMREF:thm_4_1]] starts with any strictly positive
normalized joint law $q$ on a finite product space. For a positive
product reference $p$ and the product $\hat m(q)$ of the marginals,
`MathlibProofs.entanglement_decomposition_generalK` proves

- non-negativity of the multi-information $0 \le D(q\,\|\,\hat m(q))$;
- the KL chain-rule identity
  $D(q\,\|\,p) = D(q\,\|\,\hat m(q)) + \sum_i q_i\log(m_i/p_i)$;
- $m$-projection minimality.

The lemma `streamMarginal_productDist` verifies that the product
reproduces each marginal. This lets us evaluate the residual KL under
the projection. For the full free-energy identity,
`free_energy_decomposition_at` combines the KL result with the
cost and prior terms. The result at the Gibbs posterior is

$F[q_\lambda] = \sum_k F[q^k_\lambda] + \gamma\lambda\langle K_c\rangle + \log Z_E(\lambda) - \lambda\langle J\rangle + I(q_\lambda)$.

`MathlibProofs.PolicyEnergy.posterior_decomposition` proves this
specialization with both coupling potentials and stream costs.
The earlier `free_energy_decomposition_full` uses the tilted prior
as its trial law. The release gate `scripts/build_mathlib_proofs.py`
builds the library and checks each public theorem with `#print axioms`.
A missing result or an unexpected axiom fails the gate.

## How the verification stack composes {-}

The stock-Lean [[VAR:lean_toolchain_version]] boundary proves algebraic
identities such as regrouping the decomposition terms and evaluating
the verdict. It also records caller-supplied assumptions as typed
witnesses. The independent Mathlib results concern real arithmetic.
They leave the task of constructing a particular Float witness to
the caller.

The pymdp harness in [[SECREF:pymdp_harness]] reports a maximum
decomposition residual of
$[[VAR:coupling_ablation_decomposition_residual_max:.2e]]$ on the
coupling-ablation suite. The dashboard also reports
`decomposition_lhs_eq_rhs_max_residual`. For the zero-cost binary
Ising grid, the exact free energy is zero. Lean checks the measured
values on both sides against this exact value and against each other.
A general rounding bound for the implementation remains open
([[SECREF:discussion]]).

## Where to read the per-row content {-}

[[SECREF:lean_plan]] contains the per-theorem surface: the live
source, the analytic content each row certifies in the boundary
fragment, and the real statements in the separate Mathlib package. The auto-generated theorem map at
[`docs/reference/_theorem_map.md`](../reference/_theorem_map.md)
indexes every theorem by its four-track wiring (registry label →
manuscript token → Lean declaration → Python witness → test gate),
and `docs/reference/veridical_status.md` carries the per-row
`status:` (proved / forwarder / witness / boundary) and
`faithfulness:` (substantive / typed-API / definitional /
re-export) fields. A reader can therefore enter on any track —
manuscript theorem statement, Lean source, Python witness, or test
gate — and traverse to any other in one hop. The companion
supplement [[SECREF:app.lean_skeleton]] reproduces the live source
excerpts at chapter length so the prose → Lean traversal is
single-document.

One chapter follows:

* **[[SECREF:lean_plan]]** — the current theorem-proving surface,
  the per-row content table, the typed-API discipline that factors
  algebraic content from analytic payloads, and the Mathlib4
  namespace targets for ongoing analytic discharge.

---
