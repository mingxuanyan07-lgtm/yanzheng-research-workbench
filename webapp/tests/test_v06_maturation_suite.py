"""End-to-end tests for v0.6 maturation upgrades:
1. Declarative multi-domain micro-benchmarks (convex_opt, lora_rank, nystrom_kernel)
2. Falsification-First counterexample probes & Red-Team adversarial referee
3. Cross-project Negative-Result & Pitfall Ledger
4. Compilable LaTeX decision package (.tex) export
"""

import csv
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import engine
import experiments
import falsification_service
import micro_experiments


class FakeRedTeamModel:
    def status(self):
        return {"provider": "deepseek", "configured": True, "state": "verified", "model": "deepseek-chat"}

    def complete(self, messages):
        return (
            {
                "fatal_flaw_hypothesis": "在真实非平稳梯度噪声下固定秩可能丢失尾部关键特征子空间。",
                "degenerate_counterexample": "构造块对角突变增量矩阵可使低秩截断残差翻倍。",
                "unfair_baseline_risk": "需对齐全量微调与 LoRA 的总训练浮点运算与显存读写开销。",
                "tightened_assumption": "显式假设目标任务权重增量的稳定秩 r_stable <= r。",
            },
            {
                "id": "call-redteam-1",
                "status": "success",
                "requested_model": "deepseek-chat",
                "model": "deepseek-chat",
                "attempts": 1,
                "duration_ms": 120,
            },
        )

    def record_result(self, call):
        return None


class V06MaturationSuiteTest(unittest.TestCase):
    def test_micro_experiment_validation_blocks_unauthorized_keys_and_bounds(self):
        for bad in (
            {"template": "unknown_exec"},
            {"template": "convex_opt", "code": "import os"},
            {"template": "lora_rank", "path": "/etc/passwd"},
            {"template": "nystrom_kernel", "landmarks": [5, 5]},
            {"template": "convex_opt", "dim": 500},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                micro_experiments.validate_config(bad)

    def test_non_svd_lora_project_runs_all_three_micro_benchmarks_and_exports_csv_and_tex(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"YANZHENG_DB_PATH": str(Path(tmp) / "v06.db")}):
                from app import create_app

                app = create_app(Path(tmp) / "v06.db", model_client=FakeRedTeamModel())
                with TestClient(app) as client:
                    res = client.post(
                        "/api/projects",
                        json={
                            "initial_idea": "一阶凸优化与大模型微调的梯度步长动量收敛权衡，该方法普遍优于标准基线",
                            "goal": "experimental",
                            "resources": "laptop",
                            "time_horizon": "week",
                            "context": "希望在不依赖重型算力的前提下核验参数高效微调与优化步长收敛规律。",
                            "planning_mode": "demo",
                        },
                    )
                    self.assertEqual(res.status_code, 201, res.text)
                    proj = res.json()
                    pid = proj["id"]

                    # Answer clarification if needed or select first topic once ready
                    if proj["stage"] == "clarifying":
                        qs = proj["direction_map"]["questions"]
                        ans = {q["id"]: "聚焦受控强凸目标条件数、观测噪声与测试泛化误差对照。" for q in qs}
                        proj = client.post(f"/api/projects/{pid}/answers", json={"answers": ans}).json()

                    first_tid = proj["direction_map"]["topics"][0]["id"]
                    proj = client.post(
                        f"/api/projects/{pid}/select",
                        json={"topic_id": first_tid, "reason": "优先通过受控微实验检验优化步长与过拟合拐点。"},
                    ).json()
                    self.assertEqual(proj["stage"], "topic_selected")

                    # Original SVD runner stays strict (False for non-SVD topic), while micro-templates recommend convex_opt
                    exp_ws = client.get(f"/api/projects/{pid}/experiments").json()
                    self.assertFalse(exp_ws["supported"])
                    self.assertEqual(exp_ws["micro_templates"]["recommended_template"], "convex_opt")

                    # Execute all 3 declarative micro-benchmark templates in isolated subprocesses
                    configs = [
                        {"template": "convex_opt", "dim": 24, "condition_numbers": [10, 60], "steps": 40, "repeats": 2, "data_seed": 7},
                        {"template": "lora_rank", "d_model": 32, "true_rank": 4, "lora_ranks": [2, 4, 12], "noise_std_pct": 15, "repeats": 3, "data_seed": 11},
                        {"template": "nystrom_kernel", "n_samples": 60, "landmarks": [8, 20], "rbf_gamma_tenths": 5, "repeats": 2, "data_seed": 19},
                    ]
                    for cfg in configs:
                        run_res = client.post(f"/api/projects/{pid}/micro-experiments", json=cfg)
                        self.assertEqual(run_res.status_code, 200, run_res.text)
                        latest = run_res.json()
                        last_run = latest["experiments"][-1]
                        self.assertEqual(last_run["experiment_type"], cfg["template"])
                        self.assertEqual(last_run["status"], "success", last_run.get("error"))
                        self.assertTrue(last_run["checks"]["passed"])
                        self.assertEqual(len(last_run["datasets"][0]["matrix_sha256"]), 64)

                        csv_res = client.get(f"/api/projects/{pid}/experiments/{last_run['id']}/export?format=csv")
                        self.assertEqual(csv_res.status_code, 200)
                        parsed_rows = list(csv.DictReader(io.StringIO(csv_res.text)))
                        self.assertGreaterEqual(len(parsed_rows), 4)
                        self.assertEqual(parsed_rows[0]["experiment_type"], cfg["template"])

                    # Falsification probes + overclaim detection + Red-Team referee
                    falsif_res = client.get(f"/api/projects/{pid}/falsification")
                    self.assertEqual(falsif_res.status_code, 200)
                    falsif = falsif_res.json()
                    self.assertEqual(len(falsif["probes"]), 4)
                    self.assertTrue(all(p["falsified"] for p in falsif["probes"]))
                    self.assertGreaterEqual(len(falsif["overclaim_warnings"]), 1)

                    rt_local = client.post(f"/api/projects/{pid}/falsification/red-team", json={"use_model": False}).json()
                    self.assertEqual(rt_local["mode"], "local_symbolic_referee")
                    self.assertGreaterEqual(len(rt_local["challenges"]), 1)

                    rt_model = client.post(f"/api/projects/{pid}/falsification/red-team", json={"use_model": True}).json()
                    self.assertEqual(rt_model["mode"], "hybrid_model_and_symbolic")
                    self.assertIn("块对角", rt_model["model_critique"]["degenerate_counterexample"])

                    # Cross-project Negative-Result & Pitfall Ledger
                    pit_res = client.get(f"/api/pitfalls?project_id={pid}")
                    self.assertEqual(pit_res.status_code, 200)
                    pit = pit_res.json()
                    self.assertGreaterEqual(pit["total_entries"], 4)
                    self.assertGreaterEqual(len(pit["active_warnings"]), 1)

                    # Compilable ctexart LaTeX Decision Package (.tex) + backward-compatible Markdown default
                    md_pkg = client.get(f"/api/projects/{pid}/decision-package")
                    self.assertEqual(md_pkg.status_code, 200)
                    self.assertIn("text/markdown", md_pkg.headers.get("content-type", ""))

                    tex_pkg = client.get(f"/api/projects/{pid}/decision-package?format=tex")
                    self.assertEqual(tex_pkg.status_code, 200)
                    self.assertIn("application/x-tex", tex_pkg.headers.get("content-type", ""))
                    self.assertIn(r"\documentclass[11pt,a4paper]{ctexart}", tex_pkg.text)
                    self.assertIn(r"\section*{Reproducibility and Verification Statement}", tex_pkg.text)
                    self.assertIn(r"\end{document}", tex_pkg.text)


if __name__ == "__main__":
    unittest.main()
