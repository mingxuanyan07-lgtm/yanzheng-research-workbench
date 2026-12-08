import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

import benchmark_service
import benchmark_sources
import competition_showcase
import lean_sketch_service
import review_bridge
import storage
import verification_pipeline


class CompetitionProductTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name)
        with patch.dict(os.environ, {"YANZHENG_DB_PATH": str(root / "import.db")}):
            from app import create_app
        cls.app = create_app(root / "product.db")
        cls.client = TestClient(cls.app)
        cls.addClassCleanup(cls.client.close)

    def fresh(self, name="task_b_pca"):
        project, originals = benchmark_service.create_task_project(name, with_original=True)
        self.app.state.store.create(project, originals=originals)
        return project

    def test_case_resources_match_pinned_pdf_model_text_and_pages(self):
        before = len(self.app.state.store.list())
        for case in ("a", "b"):
            base = "/api/showcase/cases/" + case
            data = self.client.get(base).json()
            self.assertEqual(data["review_origin"], "archived")
            pdf = self.client.get(base + "/paper")
            self.assertEqual(pdf.content[:5], b"%PDF-")
            self.assertEqual(hashlib.sha256(pdf.content).hexdigest(), data["paper_sha256"])
            raw = self.client.get(base + "/response").content
            self.assertEqual(hashlib.sha256(raw).hexdigest(), data["response_sha256"])
            self.assertIn(data["model_claim"], raw.decode())
            self.assertEqual([e["page"] for e in data["excerpts"]], [26, 27] if case == "a" else [3, 4])
            self.assertTrue(all(len(e["quote"]) == e["end"] - e["start"] for e in data["excerpts"]))
        self.assertEqual(len(self.app.state.store.list()), before)
        self.assertEqual(self.client.get("/api/showcase/cases/b/results").status_code, 404)

    def test_complete_paired_grid_and_download_are_consistent(self):
        base = "/api/showcase/cases/a"
        rows = self.client.get(base + "/results").content
        run = self.client.get(base + "/run").json()
        self.assertEqual(hashlib.sha256(rows).hexdigest(), run["results_sha256"])
        actual = competition_showcase.paired_results()
        self.assertEqual((actual["pairs"], len(actual["cells"]), actual["runs"]), (90, 18, 540))
        self.assertLess(actual["maximum_spectral_ratio_difference"], 3e-15)
        for cell in actual["cells"]:
            self.assertEqual(cell["block_products"], 2 * cell["q"] + 2)
            if not cell["q"]:
                self.assertEqual(cell["each_step"]["spectral_ratio"], cell["final_only"]["spectral_ratio"])

    def test_unavailable_pdf_does_not_create_project(self):
        before = len(self.app.state.store.list())
        with patch.object(benchmark_sources, "PAPER_DIR", Path(self.temp.name)):
            response = self.client.post("/api/evaluation/tasks/task_b_pca/create", json={})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(self.client.get("/api/showcase/cases/b").status_code, 503)
        self.assertEqual(len(self.app.state.store.list()), before)

    def test_create_rollback_and_exact_originals_in_first_opened_project(self):
        store = self.app.state.store
        project, originals = benchmark_service.create_task_project("task_c_error_split", with_original=True)
        doc = project["paper_documents"][0]
        with self.assertRaises(ValueError):
            store.create(project, originals={doc["id"]: b"broken"})
        with self.assertRaises(storage.ProjectNotFound):
            store.get(project["id"])
        store.create(project, originals=originals)
        response = self.client.get(f"/api/projects/{project['id']}/documents/{doc['id']}/original")
        self.assertEqual(response.status_code, 200, response.text[:80] if response.status_code != 200 else "")
        self.assertEqual(response.content, originals[doc["id"]])
        self.assertEqual(project.get("model_calls", []), [])
        self.assertEqual(project["direction_map"]["intake"]["known"]["selection_origin"], "curated_example")
        self.assertEqual([n["document_anchor"]["page"] for n in project["reading_notes"]], [54, 55])
        self.assertTrue(all(n["origin"] == "curated_example" for n in project["reading_notes"]))
        backup = storage.create_backup([project])
        self.assertTrue(storage.parse_backup(backup))

    def test_each_support_or_limit_requires_its_own_current_matching_note(self):
        project = self.fresh()
        def result():
            audit = benchmark_service.evaluate_project(project)
            return next(c["status"] for c in audit["judgment_soundness"]["checks"] if c["id"] == "claim_to_evidence_alignment")
        self.assertEqual(result(), "passed")
        claims = [c for t in project["direction_map"]["topics"] for c in t["evidence"] if c["relation"] in ("supports","limits")]
        self.assertGreaterEqual(len(claims), 2)
        claims[0]["note_snapshot"]["note_sha256"] = "0" * 64
        self.assertEqual(result(), "failed")

    def test_review_file_version_citations_idempotency_and_history(self):
        p = self.fresh()
        base = "/api/projects/" + p["id"] + "/ai-review"
        packet = self.client.get(base + "/packet").json()
        self.assertNotIn("pages", packet["context"])
        note_id = packet["context"]["notes"][0]["id"]
        body = {"packet_sha256": packet["packet_sha256"], "evidence": "traceable", "note_ids": [note_id],
                "evidence_reason": "可以按页核对", "judgment": "narrow", "judgment_reason": "缺少配对基线", "next_step":"补充比较指标"}
        self.assertEqual(self.client.post(base + "/import", json={**body, "note_ids": ["foreign"]}).status_code, 400)
        self.assertEqual(self.client.post(base + "/import", json={**body, "packet_sha256": "b" * 64}).status_code, 409)
        for _ in range(2):
            saved = self.client.post(base + "/import", json=body)
            self.assertEqual(saved.status_code, 200, saved.text[:180])
            self.assertEqual(len(saved.json()["records"]), 1)
        self.assertEqual(saved.json()["records"][0]["origin"], "imported_file")
        backup = storage.create_backup([self.app.state.store.get(p["id"])])
        restored = storage.restored_projects(storage.parse_backup(backup))[0]
        self.assertIn("backup_restore", restored["proposal_ai_reviews"][0])
        self.app.state.store.update(p["id"], lambda obj: obj["direction_map"].update(initial_idea="修订后的问题"))
        self.assertEqual(self.client.post(base + "/import", json=body).status_code, 409)
        state = self.client.get(base).json()
        self.assertNotEqual(state["packet_sha256"], state["records"][0]["result"]["packet_sha256"])

    def test_online_review_validates_response_and_records_actual_provider(self):
        p = self.fresh()
        base = "/api/projects/" + p["id"] + "/ai-review"
        packet = self.client.get(base + "/packet").json()
        body = {"packet_sha256": packet["packet_sha256"], "evidence":"partial","note_ids":[],
                "evidence_reason":"全文范围有限","judgment":"narrow","judgment_reason":"先核对范围","next_step":"补上指标"}
        reply = {"status":"completed", "id":"test-response", "model":"test-model-snapshot",
                 "output":[{"type":"message","content":[{"type":"output_text","text":json.dumps(body)}]}]}
        def local_transport(request, timeout):
            sent = json.loads(request.data)
            self.assertFalse(sent["store"])
            self.assertTrue(sent["text"]["format"]["strict"])
            self.assertEqual(json.loads(sent["input"])["packet_sha256"], packet["packet_sha256"])
            return io.BytesIO(json.dumps(reply).encode())
        with patch.dict(os.environ, {"OPENAI_API_KEY":"local-fixture", "YANZHENG_REVIEW_MODEL":"test-model"}), patch.object(review_bridge.urllib.request,"urlopen", side_effect=local_transport):
            res = self.client.post(base + "/run", json={})
            self.assertEqual(res.status_code, 200, res.text[:180])
            record = res.json()["records"][-1]
            self.assertEqual(record["provider_facts"], {"model":"test-model-snapshot", "response_id":"test-response"})
            self.assertEqual(record["origin"], "openai_responses")
            reply["status"] = "incomplete"
            self.assertEqual(self.client.post(base + "/run", json={}).status_code, 502)
            reply["status"] = "completed"
            reply["output"][0]["content"][0]["text"] = '{"judgment":"accept-everything"}'
            self.assertEqual(self.client.post(base + "/run", json={}).status_code, 502)
            self.assertEqual(len(self.client.get(base).json()["records"]), 1)

    def test_cannot_refute_a_false_claim_when_toolchain_is_unavailable(self):
        cfg = {"template":"grid_cardinality_check", "d1":2, "d2":3, "d3":3, "repeats":5, "claimed_total":45}
        with patch.object(lean_sketch_service.lean_worker, "probe_environment", return_value={"available":False, "error_code":"missing"}):
            result = lean_sketch_service.verify_sketch(cfg)
        self.assertEqual(result["checked_polarity"], "negation")
        self.assertEqual(result["status"], "unavailable")
        self.assertFalse(result["trust"]["passed"])

    def test_lean_report_and_archived_reviews_download_as_measured(self):
        report = self.client.get("/api/showcase/lean").json()
        self.assertEqual((report["matched"], report["total"], report["negations"]), (21, 21, 4))
        self.assertEqual([row["auditor_olean_cached"] for row in report["cache"]["runs"]], [False, True])
        self.assertTrue(all(row["status"] == "passed" for row in report["cache"]["runs"]))
        sha = hashlib.sha256(self.client.get("/api/showcase/cases/b/review").content).hexdigest()
        self.assertEqual(sha, self.client.get("/api/showcase/cases/b").json()["review_sha256"])

    def test_short_source_ids_require_unique_source_and_a_matching_read_note(self):
        p = self.fresh()
        note = p["reading_notes"][0]
        ev = {"source_id":"S001", "note_id":note["id"], "relation":"supports", "claim":"仅限所列页节"}
        payload = {"topics":[{"evidence":[ev], "known_work":"arXiv:1504.05477v41"}]}
        mapped, log = verification_pipeline.canonicalize_known_source_echoes(payload, p)
        self.assertEqual(ev["source_id"], "S001")
        self.assertEqual(log[-1]["kind"], "unique_project_source_id")
        self.assertNotEqual(mapped["topics"][0]["evidence"][0]["source_id"], "S001")
        self.assertEqual(mapped["topics"][0]["known_work"], "arXiv:1504.05477v41")
        ev["note_id"] = "foreign"
        self.assertEqual(verification_pipeline.canonicalize_known_source_echoes(payload, p)[0], payload)
        ev["note_id"] = note["id"]
        p["literature_searches"].append({**p["literature_searches"][0], "id":"another-run"})
        self.assertEqual(verification_pipeline.canonicalize_known_source_echoes(payload, p)[0], payload)

    def test_recorded_gate_replay_separates_historical_and_replayed_rates(self):
        saved = self.client.get("/api/showcase/gate-replay").json()
        self.assertEqual((saved["strict_passed"],saved["normalized_passed"],saved["total"]), (5,8,9))
        self.assertEqual(sum(r["with_normalization"]["accepted"] and not r["strict"]["accepted"] for r in saved["calls"]),3)
        rows = {r["id"] for r in saved["calls"]}
        self.assertEqual(len(rows), 9)
        metrics = competition_showcase.recorded_metrics()
        self.assertEqual(metrics["historical"]["contract_passed"],5)
        self.assertEqual(metrics["replay"]["passed"],8)

    def test_application_persists_original_alias_and_rechecks_the_transformation(self):
        import engine
        from app import create_app
        from test_model_api import FakeModel
        from test_workflow_api import ready
        model = FakeModel()
        model.result = ready()
        p = benchmark_service.create_task_project("task_b_pca")
        engine.reopen_project(p)
        for topic in model.result["topics"]:
            topic["evidence"] = [{"source_id":"S001", "note_id":p["reading_notes"][0]["id"],
                                  "relation":"supports", "claim":"限于摘录所列指标"}]
        app = create_app(Path(self.temp.name)/"gate.db", model_client=model)
        app.state.store.create(p)
        with TestClient(app) as client:
            base = "/api/projects/" + p["id"]
            response = client.post(base + "/advance", json={"material":"核对已保存的两处证据。"})
            self.assertEqual(response.status_code, 200, response.text[:180])
            pending = response.json()["workflow"]["pending_proposal"]
            self.assertEqual(pending["provider_payload"], model.result)
            self.assertTrue(pending["source_normalizations"])
            self.assertTrue(pending["submitted_payload"]["topics"][0]["evidence"][0]["source_id"].startswith("lit_"))
            verification_pipeline.validate_pending_integrity(app.state.store.get(p["id"]), pending, "direction")
            app.state.store.update(p["id"], lambda obj: obj["workflow"]["pending_proposal"]["provider_payload"].update(revision_note="变造提议"))
            rejected = client.post(base + "/direction/proposals/" + pending["id"] + "/accept", json={})
            self.assertEqual(rejected.status_code, 400)
