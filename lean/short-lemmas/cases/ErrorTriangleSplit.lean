namespace YanzhengCases
theorem error_triangle_split (e_total e_proj e_trunc bound₁ bound₂ : Int)
    (h_split : e_total ≤ e_proj + e_trunc)
    (h_proj : e_proj ≤ bound₁)
    (h_trunc : e_trunc ≤ bound₂) :
    e_total ≤ bound₁ + bound₂ := by
  omega
end YanzhengCases
