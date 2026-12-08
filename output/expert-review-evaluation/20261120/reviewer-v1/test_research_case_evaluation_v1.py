"""Independent case review: real artifacts, analytical counterexamples and tampering."""
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("research_evaluation", ROOT / "scripts/evaluate_research_cases.py")
evaluation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(evaluation)
CASES = ROOT / "output/public-cases/20261023"


class ResearchCaseEvaluationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.a = evaluation.load(CASES / "A/project.json")
        cls.b = evaluation.load(CASES / "B/project.json")
        cls.revision = evaluation.make_revision(CASES)

    def test_real_artifacts_replay_without_model_network_subprocess_or_database(self):
        with patch("socket.create_connection", side_effect=AssertionError("No network")), \
             patch("subprocess.run", side_effect=AssertionError("No worker/model/Lean")):
            report, _ = evaluation.evaluate(CASES)
        self.assertEqual(report["summary"]["technical_case_passes"], 2)
        self.assertEqual(report["historical_model_audit"]["historical_calls"], 9)
        self.assertEqual(report["historical_model_audit"]["total_tokens"], 108106)
        self.assertEqual(report["new_model_calls"], 0)
        self.assertFalse(report["independent_expert_certification"])
        self.assertEqual(report["frozen_input_integrity"]["status"], "pass")

    def test_accepted_historical_model_plan_is_not_scored_as_scientifically_correct(self):
        accepted = next(p for p in self.a["workflow"]["proposals"] if p["status"] == "accepted")
        judged = evaluation.model_judgment(accepted["payload"], "A")
        self.assertEqual(judged["status"], "requires_revision")
        self.assertIn("A_grid_count", {f["id"] for f in judged["findings"]})
        self.assertIn("A_unread_prior_work_claim", {f["id"] for f in judged["findings"]})

    def test_real_rejected_PCA_formula_and_figure_dataset_errors_are_found(self):
        findings = {f["id"] for p in self.b["workflow"]["proposals"]
                    for f in evaluation.model_judgment(p["payload"], "B")["findings"]}
        self.assertTrue({"B_wrong_per_vector_formula", "B_figure1_dataset_misidentification",
                         "B_presupposed_algorithm_failure"} <= findings)

    def test_exact_locatable_short_quote_does_not_cover_stability_or_qr_steps(self):
        note = self.a["reading_notes"][0]
        self.assertTrue(evaluation.exact_anchor(self.a, note["run_id"], note["source_id"], note["document_anchor"]))
        coverage = evaluation.a_fragment_coverage([note["document_anchor"]])
        self.assertEqual(coverage, {"stabilization_rationale": False, "algorithm_qr_steps": False})
        self.assertTrue(all(evaluation.a_fragment_coverage([i["anchor"] for i in self.revision["anchors"]]).values()))

    def test_same_local_source_id_cannot_borrow_another_papers_anchor(self):
        project = copy.deepcopy(self.a)
        project["paper_documents"] += copy.deepcopy(self.b["paper_documents"])
        project["literature_searches"] += copy.deepcopy(self.b["literature_searches"])
        a_note, b_note = project["reading_notes"][0], self.b["reading_notes"][0]
        self.assertEqual(a_note["source_id"], b_note["source_id"])
        self.assertFalse(evaluation.exact_anchor(project, a_note["run_id"], a_note["source_id"], b_note["document_anchor"]))

    def test_another_paper_version_in_note_cannot_be_laundered_by_a_valid_file_hash(self):
        project = copy.deepcopy(self.a)
        project["reading_notes"][0]["bibliographic_snapshot"]["versions"] = ["0909.4061v1"]
        by_id = {x["id"]: x["status"] for x in evaluation.audit_case(CASES, "A", project)["technical_checks"]}
        self.assertEqual(by_id["fixed_pdf_bytes"], "pass")
        self.assertEqual(by_id["note_bibliographic_version"], "fail")

    def test_snapshot_cannot_upgrade_scope_even_when_its_note_hash_is_still_valid(self):
        project = copy.deepcopy(self.a)
        snapshot = project["workflow"]["proposals"][0]["payload"]["topics"][0]["evidence"][0]["note_snapshot"]
        snapshot["bibliographic_snapshot"]["versions"] = ["0909.4061v1"]
        by_id = {x["id"]: x["status"] for x in evaluation.audit_case(CASES, "A", project)["technical_checks"]}
        self.assertEqual(by_id["historical_evidence_snapshot_chain"], "fail")

    def test_rehashed_saved_page_is_still_compared_with_actual_pdf(self):
        project = copy.deepcopy(self.a)
        d = project["paper_documents"][0]
        p = d["pages"][25]
        p["text"] += " fabricated source statement"
        p["text_sha256"] = evaluation.sha(p["text"].encode())
        d["text_sha256"] = evaluation.sha(json.dumps([p["text"] for p in d["pages"]],
            ensure_ascii=False, separators=(",", ":")).encode())
        checked = evaluation.audit_case(CASES, "A", project)
        by_id = {x["id"]: x["status"] for x in checked["technical_checks"]}
        self.assertEqual(by_id["stored_text_integrity"], "pass")
        self.assertEqual(by_id["pdf_to_reviewed_saved_pages"], "fail")
        self.assertEqual(checked["technical_status"], "fail")

    def test_rehashed_forged_request_cannot_replace_frozen_benchmark_input(self):
        with tempfile.TemporaryDirectory(prefix="research-evaluation-") as folder:
            root = Path(folder)
            (root / "MANIFEST.json").write_bytes((CASES / "MANIFEST.json").read_bytes())
            calls = evaluation.load(CASES / "model-calls.json")
            calls[0]["input_sha256"] = "0" * 64
            path = root / "model-calls.json"
            path.write_text(json.dumps(calls), encoding="utf-8")
            self.assertEqual(evaluation.audit_frozen_inputs(root, [path])["status"], "fail")

    def test_modified_provider_return_text_and_request_messages_fail_audit(self):
        calls = evaluation.load(CASES / "model-calls.json")[:1]
        call = calls[0]
        audit = evaluation.load(CASES / "model-audit" / (call["id"] + ".json"))
        for part in ("response", "request"):
            changed = copy.deepcopy(audit)
            if part == "response":
                changed["response_capture"]["text"] += " invented continuation"
            else:
                changed["messages"][1]["content"] += " invented evidence"
            self.assertEqual(evaluation.audit_calls(CASES, calls, {call["id"]: changed})["status"], "fail")

    def test_revised_protocol_rejects_missing_qr_fragment_wrong_version_and_45_count(self):
        self.assertEqual(evaluation.revision_judgment(self.revision, CASES)["status"], "pass_within_explicit_rubric")
        mutations = (lambda r: r.update(source_version="0909.4061v1"),
                     lambda r: r.update(anchors=r["anchors"][:1]),
                     lambda r: r["protocol"].update(configuration_count=45),
                     lambda r: r["protocol"].update(same_budget_claim=True),
                     lambda r: r["protocol"].update(formal_90_configuration_experiment_executed=True),
                     lambda r: r.update(independent_expert_certification=True))
        for mutate in mutations:
            revision = copy.deepcopy(self.revision)
            mutate(revision)
            self.assertEqual(evaluation.revision_judgment(revision, CASES)["status"], "requires_revision")

    def test_missing_or_shifted_excerpt_does_not_get_positive_revision_coverage(self):
        for changed in (self.a["reading_notes"][0]["document_anchor"],
                        self.revision["anchors"][0]["anchor"] | {"start": True},
                        self.revision["anchors"][0]["anchor"] | {"quote": "unread statement"}):
            revision = copy.deepcopy(self.revision)
            revision["anchors"][0]["anchor"] = copy.deepcopy(changed)
            self.assertEqual(evaluation.revision_judgment(revision, CASES)["status"], "requires_revision")

    def test_actual_single_metric_pca_claim_has_analytic_counterexample(self):
        bad = evaluation.diagonal_pca([10, 10, 1], 2)
        self.assertTrue(bad["spectral_metric_pass"])
        self.assertFalse(bad["per_vector_metric_pass"])
        self.assertEqual((bad["spectral_residual_squared"], bad["captured_variance"], bad["per_vector_variance_error"]), (10, 1, 9))
        self.assertFalse(bad["specific_algorithm_output_proved"])
        # An exact leading component passes; the evaluator must not predetermine every PCA run fails.
        good = evaluation.diagonal_pca([9, 4, 1], 0)
        self.assertTrue(good["spectral_metric_pass"] and good["per_vector_metric_pass"])

    def test_repeated_singular_values_do_not_make_rotated_optimal_component_wrong(self):
        repeated = evaluation.diagonal_pca([10, 10, 1], 1)
        self.assertEqual(repeated["per_vector_variance_error"], 0)
        self.assertTrue(repeated["per_vector_metric_pass"])
        self.assertNotEqual(evaluation.independent_math()["B_counterexample"]["per_vector_variance_error"],
                            evaluation.independent_math()["B_counterexample"]["wrong_projection_norm_squared"])


if __name__ == "__main__":
    unittest.main()
