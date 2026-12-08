namespace YanzhengCases
theorem pca_variance_gap_witness :
    ∃ (s₁ s₂ s₃ : Nat),
      s₁ = 10 ∧ s₂ = 10 ∧ s₃ = 1 ∧
      s₁ ≤ (1 + 0) * s₂ ∧
      s₁ - s₃ = 9 ∧ s₃ < s₁ := by
  refine ⟨10, 10, 1, rfl, rfl, rfl, ?_, rfl, ?_⟩
  · decide
  · decide
end YanzhengCases
