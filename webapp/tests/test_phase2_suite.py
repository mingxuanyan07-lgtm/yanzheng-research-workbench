"""Phase 2 End-to-End Test Suite:
1. Local Hybrid Claim-Quote Entailment & Over-Extrapolation Detector
2. Hybrid Edge-Cloud Privacy Vault & Outbound Desensitization Auditor
3. Structured Theorem / Lemma / Formula Block Extractor (Exact Unicode Codepoint Offsets)
4. Controlled Parameterized Lean 4.33.1 Sketch-to-Tactic Verifier (Prove True & Refute False)
"""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import entailment_service
import lean_sketch_service
import literature_service


class Phase2MaturationSuiteTest(unittest.TestCase):
    def test_local_entailment_catches_quantifier_escalation_polarity_conflict_and_aligns_valid_claims(self):
        aligned = entailment_service.evaluate_pair(
            "Theorem 4.5 shows randomized subspace iteration requires 2q+2 matrix-vector passes.",
            "HMT 定理指出随机子空间迭代共需 2q+2 次矩阵乘法访问。",
            relation="supports",
        )
        self.assertIn(aligned["verdict"], ("aligned", "low_overlap_review"))

        escalated = entailment_service.evaluate_pair(
            "When the matrix satisfies local incoherence, uniform sampling approximates the subspace.",
            "该方法在所有任意矩阵上无条件普遍优于精确分解。",
            relation="supports",
        )
        self.assertEqual(escalated["verdict"], "extrapolation_warning")
        self.assertTrue(escalated["quantifier_escalated"])

        flipped = entailment_service.evaluate_pair(
            "Counterexample: single-vector variance fails to distinguish optimal rotated subspaces when sigma_1 = sigma_2.",
            "实验证明单向量指标足以正面支撑主成分唯一收敛。",
            relation="supports",
        )
        self.assertEqual(flipped["verdict"], "polarity_conflict")

    def test_privacy_desensitizer_redacts_emails_paths_and_unpublished_markers(self):
        raw = r"联系作者 alice@fudan.edu.cn，见本机路径 C:\Users\Secret\draft.pdf 中的未发表手稿与手机 13812345678。"
        cleaned, hits = entailment_service.desensitize_text(raw)
        rule_ids = {h["rule_id"] for h in hits}
        self.assertEqual(rule_ids, {"email", "local_path", "unpublished_tag", "phone_cn"})
        self.assertNotIn("alice@fudan.edu.cn", cleaned)
        self.assertNotIn("13812345678", cleaned)

    def test_document_block_extractor_produces_cryptographically_valid_codepoint_anchors(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.dict(os.environ, {"YANZHENG_DB_PATH": str(Path(tmp) / "p2.db")}):
                from app import create_app

                app = create_app(Path(tmp) / "p2.db")
                with TestClient(app) as client:
                    created = client.post("/api/evaluation/tasks/task_a_rsvd/create", json={}).json()
                    pid = created["id"]
                    doc = created["paper_documents"][0]
                    blocks_res = client.get(f"/api/projects/{pid}/documents/{doc['id']}/blocks")
                    self.assertEqual(blocks_res.status_code, 200)
                    blocks = blocks_res.json()["blocks"]
                    self.assertGreaterEqual(len(blocks), 1)

                    # Every extracted block must pass literature_service.validate_document_anchor!
                    proj_full = client.get(f"/api/projects/{pid}").json()
                    for blk in blocks[:5]:
                        validated = literature_service.validate_document_anchor(
                            proj_full,
                            doc["run_id"],
                            doc["source_id"],
                            {
                                "document_id": blk["document_id"],
                                "page": blk["page"],
                                "start": blk["start"],
                                "end": blk["end"],
                                "quote": blk["quote"],
                                "file_sha256": blk["file_sha256"],
                                "page_sha256": blk["page_sha256"],
                            },
                        )
                        self.assertEqual(validated["quote"], blk["quote"])

                    ent_res = client.get(f"/api/projects/{pid}/entailment")
                    self.assertEqual(ent_res.status_code, 200)
                    self.assertEqual(ent_res.json()["execution_mode"], "100%_local_cpu_zero_upload")

                    priv_res = client.get(f"/api/projects/{pid}/privacy-audit")
                    self.assertEqual(priv_res.status_code, 200)
                    self.assertGreater(priv_res.json()["vault_summary"]["local_vault_bytes"], 0)

                    # Controlled Lean 4.33.1 Sketch-to-Tactic Verifier: blocks code injection, proves valid & refutes false
                    with self.assertRaises(ValueError):
                        lean_sketch_service.validate_and_synthesize({"template": "pass_budget_compare", "code": "sorry"})

                    valid_sketch = client.post(
                        f"/api/projects/{pid}/lean/sketch",
                        json={"template": "grid_cardinality_check", "d1": 3, "d2": 3, "d3": 3, "repeats": 3, "claimed_total": 81, "tactic": "decide"},
                    )
                    self.assertEqual(valid_sketch.status_code, 200, valid_sketch.text)
                    sk_ok = valid_sketch.json()["sketch"]
                    if sk_ok["status"] != "unavailable":
                        self.assertEqual(sk_ok["status"], "passed", sk_ok)
                        self.assertTrue(sk_ok["trust"]["passed"])
                        self.assertEqual(sk_ok["trust"]["sorry_axioms"], [])

                        false_sketch = client.post(
                            f"/api/projects/{pid}/lean/sketch",
                            json={"template": "grid_cardinality_check", "d1": 3, "d2": 3, "d3": 3, "repeats": 3, "claimed_total": 45, "tactic": "decide"},
                        )
                        self.assertEqual(false_sketch.status_code, 200)
                        self.assertEqual(false_sketch.json()["sketch"]["status"], "refuted")


if __name__ == "__main__":
    unittest.main()
