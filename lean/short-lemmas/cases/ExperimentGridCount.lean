namespace YanzhengCases
theorem experiment_grid_count (r p f s : Nat)
    (hr : r = 2) (hp : p = 3) (hf : f = 3) (hs : s = 5) :
    r * p * f * s = 90 ∧ r * p * f * s ≠ 45 := by
  subst hr; subst hp; subst hf; subst hs
  decide
end YanzhengCases
