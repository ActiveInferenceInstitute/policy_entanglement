module
public import MathlibProofs.FiniteKL

@[expose] public section

/-!
# Observation-conditioned finite-horizon inference

A policy can depend on the state reached after each predicted observation.
The reference policy uses the same observation kernel. Thus its path KL
charges decisions but does not charge for the observations themselves.
-/
noncomputable section
namespace MathlibProofs.Lookahead
open Real

structure Law (X : Type) [Fintype X] where
  mass : X → ℝ
  pos : ∀ i, 0 < mass i
  unit : ∑ i, mass i = 1

variable {X Y : Type} [Fintype X] [Fintype Y]

def joint (p : Law X) (r : X → Law Y) : Law (X × Y) where
  mass z := p.mass z.1 * (r z.1).mass z.2
  pos z := mul_pos (p.pos z.1) ((r z.1).pos z.2)
  unit := by
    rw [Fintype.sum_prod_type]
    simp only [← Finset.mul_sum, Law.unit, mul_one]

def vfe (p r : Law X) (c : X → ℝ) : ℝ :=
  ∑ i, p.mass i * (c i + log (p.mass i / r.mass i))

/-- Chain rule for free energy under dependent sampling. -/
theorem chain (p r : Law X) (u v : X → Law Y) (c : X → ℝ) (d : X → Y → ℝ) :
    vfe (joint p u) (joint r v) (fun z => c z.1 + d z.1 z.2) =
    vfe p r (fun i => c i + vfe (u i) (v i) (d i)) := by
  unfold vfe
  rw [Fintype.sum_prod_type]
  apply Finset.sum_congr rfl
  intro i _
  simp only [joint]
  have step (j : Y) :
      p.mass i * (u i).mass j *
        (c i + d i j + log (p.mass i * (u i).mass j / (r.mass i * (v i).mass j))) =
      p.mass i * ((u i).mass j * (c i + log (p.mass i / r.mass i)) +
        (u i).mass j * (d i j + log ((u i).mass j / (v i).mass j))) := by
    rw [log_div (mul_pos (p.pos i) ((u i).pos j)).ne' (mul_pos (r.pos i) ((v i).pos j)).ne',
      log_mul (p.pos i).ne' ((u i).pos j).ne', log_mul (r.pos i).ne' ((v i).pos j).ne',
      log_div (p.pos i).ne' (r.pos i).ne', log_div ((u i).pos j).ne' ((v i).pos j).ne']
    ring
  simp_rw [step]
  rw [← Finset.mul_sum, Finset.sum_add_distrib, ← Finset.sum_mul, (u i).unit]
  ring

def normalizer (r : Law X) (c : X → ℝ) := ∑ i, r.mass i * exp (-c i)

theorem normalizer_pos (r : Law X) (c : X → ℝ) : 0 < normalizer r c := by
  have h : (Finset.univ : Finset X).Nonempty := by
    by_contra he
    have h0 := r.unit
    rw [Finset.not_nonempty_iff_eq_empty.mp he, Finset.sum_empty] at h0
    exact zero_ne_one h0
  exact Finset.sum_pos (fun i _ => mul_pos (r.pos i) (exp_pos _)) h

def gibbs (r : Law X) (c : X → ℝ) : Law X where
  mass i := r.mass i * exp (-c i) / normalizer r c
  pos i := div_pos (mul_pos (r.pos i) (exp_pos _)) (normalizer_pos r c)
  unit := by
    rw [← Finset.sum_div]
    exact div_self (normalizer_pos r c).ne'

/-- The soft minimum is attained by the normalized exponential tilt. -/
theorem gibbs_value (r : Law X) (c : X → ℝ) :
    vfe (gibbs r c) r c = -log (normalizer r c) := by
  have h (i : X) : c i + log ((gibbs r c).mass i / r.mass i) = -log (normalizer r c) := by
    rw [log_div ((gibbs r c).pos i).ne' (r.pos i).ne']
    simp only [gibbs]
    rw [log_div (mul_pos (r.pos i) (exp_pos _)).ne' (normalizer_pos r c).ne',
      log_mul (r.pos i).ne' (exp_pos _).ne', log_exp]
    ring
  unfold vfe
  simp_rw [h]
  rw [← Finset.sum_mul, Law.unit, one_mul]

theorem gibbs_minimizes (p r : Law X) (c : X → ℝ) :
    vfe (gibbs r c) r c ≤ vfe p r c := by
  have split : vfe p r c = (∑ i, p.mass i * log (p.mass i / (gibbs r c).mass i))
      - log (normalizer r c) := by
    have h (i : X) : c i + log (p.mass i / r.mass i) =
        log (p.mass i / (gibbs r c).mass i) - log (normalizer r c) := by
      rw [log_div (p.pos i).ne' (r.pos i).ne', log_div (p.pos i).ne' ((gibbs r c).pos i).ne']
      simp only [gibbs]
      rw [log_div (mul_pos (r.pos i) (exp_pos _)).ne' (normalizer_pos r c).ne',
        log_mul (r.pos i).ne' (exp_pos _).ne', log_exp]
      ring
    unfold vfe
    simp_rw [h, mul_sub]
    rw [Finset.sum_sub_distrib, ← Finset.sum_mul, p.unit, one_mul]
  rw [gibbs_value, split]
  linarith [klReal_nonneg p.mass (gibbs r c).mass p.pos (gibbs r c).pos p.unit (gibbs r c).unit]

variable {S A O : Type} [Fintype A] [Fintype O]

structure Model (S A O : Type) [Fintype A] [Fintype O] where
  prior : S → Law A
  observe : S → A → Law O
  next : S → A → O → S
  cost : S → A → ℝ

variable (M : Model S A O)

def backup (v : S → ℝ) (s : S) (a : A) : ℝ :=
  M.cost s a + ∑ o, (M.observe s a).mass o * v (M.next s a o)

def value : ℕ → S → ℝ
  | 0 => fun _ => 0
  | n + 1 => fun s => -log (normalizer (M.prior s) (backup M (value n) s))

/-- A finite path space and the two laws built over it. -/
structure Paths (S : Type) where
  space : Type
  finite : Fintype space
  policy : S → @Law space finite
  reference : S → @Law space finite
  cost : S → space → ℝ

def extend (p : Paths S) (decision : S → Law A) : Paths S := by
  let := p.finite
  exact {
    space := A × O × p.space
    finite := inferInstance
    policy := fun s => joint (decision s) fun a =>
      joint (M.observe s a) fun o => p.policy (M.next s a o)
    reference := fun s => joint (M.prior s) fun a =>
      joint (M.observe s a) fun o => p.reference (M.next s a o)
    cost := fun s z => M.cost s z.1 + p.cost (M.next s z.1 z.2.1) z.2.2
  }

def rollout : ℕ → Paths S
  | 0 => ⟨Unit, inferInstance, fun _ => ⟨fun _ => 1, fun _ => one_pos, by simp⟩,
      fun _ => ⟨fun _ => 1, fun _ => one_pos, by simp⟩, fun _ _ => 0⟩
  | n + 1 => extend M (rollout n) fun s => gibbs (M.prior s) (backup M (value M n) s)

def evaluate (p : Paths S) (s : S) : ℝ :=
  @vfe p.space p.finite (p.policy s) (p.reference s) (p.cost s)

theorem extend_value (p : Paths S) (decision : S → Law A) (s : S) :
    evaluate (extend M p decision) s =
      vfe (decision s) (M.prior s) (backup M (evaluate p) s) := by
  let := p.finite
  have obs (a : A) :
      vfe (joint (M.observe s a) fun o => p.policy (M.next s a o))
        (joint (M.observe s a) fun o => p.reference (M.next s a o))
        (fun z => p.cost (M.next s a z.1) z.2) =
      ∑ o, (M.observe s a).mass o * evaluate p (M.next s a o) := by
    have h := chain (M.observe s a) (M.observe s a) (fun o => p.policy (M.next s a o))
      (fun o => p.reference (M.next s a o)) (fun _ => 0) (fun o => p.cost (M.next s a o))
    simp only [zero_add] at h
    rw [h]
    unfold vfe
    simp only [div_self (M.observe s a |>.pos _).ne', log_one, add_zero]
    rfl
  have h := chain (decision s) (M.prior s)
    (fun a => joint (M.observe s a) fun o => p.policy (M.next s a o))
    (fun a => joint (M.observe s a) fun o => p.reference (M.next s a o))
    (M.cost s) (fun a z => p.cost (M.next s a z.1) z.2)
  simp_rw [obs] at h
  exact h

/-- VFE preservation is derived for every depth, including the terminal step. -/
theorem value_eq_path_vfe (n : ℕ) : value M n = evaluate (rollout M n) := by
  induction n with
  | zero =>
    funext s
    simp [value, evaluate, rollout, vfe]
  | succ n ih =>
    funext s
    rw [rollout, extend_value, ← ih, gibbs_value, value]

end MathlibProofs.Lookahead
