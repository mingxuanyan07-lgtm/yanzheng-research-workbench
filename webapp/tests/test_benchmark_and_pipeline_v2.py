"""Tests for known-source echo canonicalization, 5-stage pipeline, and dual-axis benchmark API."""
import copy
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import benchmark_service
import verification_pipeline as pipeline
import workflow
from test_model_api import FakeModel
from test_workflow_api import ready


class BenchmarkAndPipelineV2Test(unittest.TestCase):
    def test_known_source_echo_is_canonicalized_while_unknown_citation_still_fails_closed(self):
        project = workflow.initialize_project({
            "initial_idea": "正交化随机 SVD 复现协议",
            "goal": "experimental",
            "resources": "laptop",
            "time_horizon": "week",
            "context": "",
        })
        project["literature_searches"] = [{
            "schema_version": "1.0",
            "record_type": "research_literature_search",
            "id": "run-hmt",
            "created_at": "2026-11-28T00:00:00+00:00",
            "request": {"idea": "rsvd", "queries": ["0909.4061v2"], "providers": ["arxiv"]},
            "provenance": {"generator": "test", "live_search_performed": True,
                           "external_model_api_called": False, "new_experiments_executed": False},
            "search_log": [{"id": "Q001", "provider": "arxiv", "query": "0909.4061v2",
                            "status": "success", "result_count": 1, "attempts": 1, "error": None}],
            "sources": [{
                "id": "S001",
                "title": "Finding structure with randomness",
                "authors": ["Halko", "Martinsson", "Tropp"],
                "year_or_version": "2011",
                "versions": ["0909.4061v2"],
                "url": "https://arxiv.org/abs/0909.4061v2",
                "origin": "live_query",
                "verification": "metadata_checked",
                "locator": None,
                "checked_at": "2026-11-28T00:00:00+00:00",
                "identifiers": {"doi": "10.1137/090771806", "arxiv_id": "0909.4061v2", "openalex_id": None},
                "abstract": None,
                "access": {"is_open_access": True, "landing_page_url": "https://arxiv.org/abs/0909.4061v2",
                           "pdf_url": None, "license": None},
                "retrievals": [],
            }],
            "evidence": [],
            "limitations": [],
        }]

        # 1. Echoing KNOWN project identifiers ([S001], 0909.4061v2, 10.1137/090771806) is safely canonicalized
        raw = ready()
        raw["topics"][0]["known_work"] = "基于项目已导入文献 [S001] 与 arXiv:0909.4061v2（DOI:10.1137/090771806）梳理子空间迭代。"
        with self.assertRaises(ValueError):
            workflow.validate_payload(raw, project)
        cleaned, actions = pipeline.canonicalize_known_source_echoes(raw, project)
        self.assertGreaterEqual(len(actions), 2)
        normalized = workflow.validate_payload(cleaned, project)
        self.assertEqual(len(normalized["topics"]), 3)

        # 2. Hallucinating an UNKNOWN arXiv ID or URL STILL fails closed
        hallucinated = ready()
        hallucinated["topics"][0]["known_work"] = "参见未导入的虚构论文 arXiv:2499.99999v1 与 https://evil.example/paper.pdf"
        cleaned_bad, _ = pipeline.canonicalize_known_source_echoes(hallucinated, project)
        with self.assertRaises(ValueError):
            workflow.validate_payload(cleaned_bad, project)

    def test_protocol_consistency_catches_grid_budget_and_residual_traps(self):
        project = workflow.initialize_project({
            "initial_idea": "随机低秩逼近与 PCA 指标核查",
            "goal": "experimental",
            "resources": "laptop",
            "time_horizon": "week",
            "context": "",
        })
        flawed = ready()
        flawed["topics"][0]["first_validation"]["steps"] = [
            "在 k=10/20 与 q=0/1/2 上严格按相同矩阵访问次数对比重构误差",
            "计算投影范数 Z^T u_i 的范数偏差",
        ]
        flawed["topics"][0]["first_validation"]["success_signal"] = "残差 < 1e-10"
        flawed["topics"][0]["resources"] = ["共 45 组参数配置"]
        project["direction_map"]["topics"] = flawed["topics"]

        rep = pipeline.report(project)
        rule_ids = {f["rule_id"] for f in rep["protocol_audit"]["findings"]}
        self.assertIn("nonzero_rank_k_residual", rule_ids)
        self.assertIn("rsvd_pass_budget_monotonicity", rule_ids)
        self.assertIn("pca_per_vector_variance_formula", rule_ids)
        self.assertIn("combinatorial_grid_count", rule_ids)
        self.assertEqual(len(rep["pipeline_stages"]), 5)

    def test_benchmark_tasks_instantiate_and_pass_dual_axis_audit_via_api(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"YANZHENG_DB_PATH": str(Path(tmp) / "bench.db")}):
                from app import create_app
                app = create_app(Path(tmp) / "bench.db", model_client=FakeModel())
                with TestClient(app) as client:
                    overview = client.get("/api/evaluation/benchmark")
                    self.assertEqual(overview.status_code, 200)
                    body = overview.json()
                    self.assertEqual(len(body["tasks"]), 3)
                    self.assertTrue(body["analytical_witnesses"]["pca_plateau_counterexample"]["falsifies_single_spectral_metric_sufficiency"])

                    for tid in ("task_a_rsvd", "task_b_pca", "task_c_error_split"):
                        created_res = client.post(f"/api/evaluation/tasks/{tid}/create", json={})
                        self.assertEqual(created_res.status_code, 201, created_res.text)
                        created = created_res.json()
                        eval_res = client.get(f"/api/projects/{created['id']}/evaluation")
                        self.assertEqual(eval_res.status_code, 200)
                        ev = eval_res.json()
                        self.assertGreaterEqual(ev["evidence_reliability"]["passed_count"], 3)
                        self.assertEqual(ev["judgment_soundness"]["protocol_findings"], [])
                        self.assertGreaterEqual(ev["judgment_soundness"]["passed_count"], 4)

    def test_reproducibility_checklist_audit_and_tex_md_exports_via_api(self):
        escaped = benchmark_service._latex_escape("rSVD_q2 & 95% #1 $x$")
        self.assertIn(r"\_", escaped)
        self.assertIn(r"\&", escaped)
        self.assertIn(r"\%", escaped)
        self.assertIn(r"\#", escaped)
        self.assertIn(r"\$", escaped)

        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"YANZHENG_DB_PATH": str(Path(tmp) / "repro.db")}):
                from app import create_app
                app = create_app(Path(tmp) / "repro.db", model_client=FakeModel())
                with TestClient(app) as client:
                    # 1. Fresh minimal project surfaces actionable remediation items
                    minimal_res = client.post(
                        "/api/projects",
                        json={
                            "initial_idea": "测试复现性清单缺口诊断与跳转动作",
                            "goal": "experimental",
                            "resources": "laptop",
                            "time_horizon": "week",
                            "context": "",
                            "planning_mode": "demo",
                        },
                    )
                    self.assertEqual(minimal_res.status_code, 201, minimal_res.text)
                    minimal_id = minimal_res.json()["id"]
                    min_audit_res = client.get(f"/api/projects/{minimal_id}/reproducibility")
                    self.assertEqual(min_audit_res.status_code, 200)
                    min_audit = min_audit_res.json()
                    self.assertEqual(min_audit["schema_version"], "neurips-reproducibility-audit-v1")
                    self.assertEqual(min_audit["total_items"], 10)
                    self.assertEqual(len(min_audit["pillars"]), 4)
                    actionable = [it for it in min_audit["items"] if it["status"] != "yes" and it.get("remediation") and it.get("jump_action")]
                    self.assertGreaterEqual(len(actionable), 4)

                    # 2. Benchmark task project achieves high readiness and exports .tex / .md / .json
                    created_res = client.post("/api/evaluation/tasks/task_a_rsvd/create", json={})
                    self.assertEqual(created_res.status_code, 201, created_res.text)
                    pid = created_res.json()["id"]

                    audit_res = client.get(f"/api/projects/{pid}/reproducibility")
                    self.assertEqual(audit_res.status_code, 200)
                    audit = audit_res.json()
                    self.assertEqual(audit["total_items"], 10)
                    self.assertGreaterEqual(audit["counts"]["yes"], 7)
                    self.assertIn(audit["readiness_tier"], ("submission_ready", "nearly_ready"))
                    self.assertIn(r"\section*{Reproducibility and Verification Statement}", audit["latex_statement"])
                    self.assertIn("NeurIPS / ICML", audit["markdown_report"])

                    tex_res = client.get(f"/api/projects/{pid}/reproducibility-export?format=tex")
                    self.assertEqual(tex_res.status_code, 200)
                    self.assertIn("application/x-tex", tex_res.headers.get("content-type", ""))
                    self.assertIn(".tex", tex_res.headers.get("content-disposition", ""))
                    self.assertIn(r"\section*{Reproducibility and Verification Statement}", tex_res.text)

                    md_res = client.get(f"/api/projects/{pid}/reproducibility-export?format=md")
                    self.assertEqual(md_res.status_code, 200)
                    self.assertIn("text/markdown", md_res.headers.get("content-type", ""))
                    self.assertIn(".md", md_res.headers.get("content-disposition", ""))
                    self.assertIn("Reproducibility Checklist", md_res.text)

                    json_res = client.get(f"/api/projects/{pid}/reproducibility-export?format=json")
                    self.assertEqual(json_res.status_code, 200)
                    self.assertEqual(json_res.json()["project_id"], pid)


if __name__ == "__main__":
    unittest.main()
