"""Offline two-axis review of frozen public research cases; no app/model imports.

This is a transparent, task-specific reviewer rubric, not a semantic truth oracle.
It reproduces historical artifacts and small analytical checks, never new Qwen calls.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import logging
import math
import platform
from importlib.metadata import version
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import re
from urllib.parse import quote

REPO = Path(__file__).resolve().parents[1]
DEFAULT_CASES = REPO / "output/public-cases/20261023"
PAPERS = {
    "A": {"version": "0909.4061v2", "sha256": "d5d99d95b3d9657de6413f4c26d635238103ef9cf1a28ff1b7fde531cf11f6be",
          "pages": (26, 27), "task": "正交化随机SVD实现与可执行误差—代价复现协议"},
    "B": {"version": "1504.05477v4", "sha256": "3a18b5d13eaf2286f4a6d8e4862ba62dc90c686459703869c2e9bab25aa27792",
          "pages": (3, 4), "task": "否定单一谱残差足以验收PCA的一般推断，收窄指标协议"},
}
ANCHOR_FIELDS = {"document_id", "page", "start", "end", "quote", "file_sha256", "page_sha256"}
FROZEN_MANIFEST_SHA256 = "7d5efb50b87580e024de00591217ee0a6c31b115db3802758755f7f7695884a5"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def compact(value):
    return "".join(c for c in str(value) if not c.isspace()).lower()


def a_fragment_coverage(anchors):
    rationale = any("betweeneachapplication" in compact(a.get("quote", ""))
                    and "orthonormaliz" in compact(a.get("quote", "")).replace("-", "")
                    and a.get("page") == 26 for a in anchors)
    algorithm = any("algorithm4.4" in compact(a.get("quote", ""))
                    and "qrfactorization" in compact(a.get("quote", ""))
                    and a.get("page") == 27 for a in anchors)
    return {"stabilization_rationale": rationale, "algorithm_qr_steps": algorithm}


def result(identifier, ok, reason, *, basis=None):
    item = {"id": identifier, "status": "pass" if ok else "fail", "reason": reason}
    if basis is not None:
        item["basis"] = basis
    return item


def extracted_pages(case_root, key):
    """Re-extract the reviewed PDF pages; refuse substituted bytes before parsing."""
    from pypdf import PdfReader
    paper = PAPERS[key]
    path = Path(case_root) / "sources" / (paper["version"] + ".pdf")
    if sha(path.read_bytes()) != paper["sha256"]:
        raise ValueError("PDF与评估固定版本字节不一致")
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    reader = PdfReader(path)
    return {n: (reader.pages[n - 1].extract_text() or "").replace("\r\n", "\n").replace("\r", "\n")
            for n in paper["pages"]}


def exact_anchor(project, run_id, source_id, anchor):
    """Independent validation; intentionally never calls product validation code."""
    try:
        if not isinstance(anchor, dict) or set(anchor) != ANCHOR_FIELDS:
            return False
        document = next(d for d in project["paper_documents"] if d["id"] == anchor["document_id"])
        if (document["run_id"], document["source_id"]) != (run_id, source_id):
            return False
        if not any(r["id"] == run_id and any(s["id"] == source_id for s in r["sources"])
                   for r in project["literature_searches"]):
            return False
        if any(type(anchor[k]) is not int for k in ("page", "start", "end")):
            return False
        if not 1 <= anchor["page"] <= len(document["pages"]):
            return False
        page = document["pages"][anchor["page"] - 1]
        text, selected = page["text"], anchor["quote"]
        return (page["number"] == anchor["page"] and isinstance(selected, str) and bool(selected.strip())
                and len(selected) <= 4000 and 0 <= anchor["start"] < anchor["end"] <= len(text)
                and text[anchor["start"]:anchor["end"]] == selected
                and document["file_sha256"] == anchor["file_sha256"]
                and page["text_sha256"] == anchor["page_sha256"] == sha(text.encode("utf-8")))
    except (KeyError, TypeError, StopIteration, IndexError):
        return False


def audit_case(case_root, key, project=None):
    root, paper = Path(case_root), PAPERS[key]
    project = project if project is not None else load(root / key / "project.json")
    checks = []
    try:
        document = project["paper_documents"][0]
        run = next(r for r in project["literature_searches"] if r["id"] == document["run_id"])
        source = next(s for s in run["sources"] if s["id"] == document["source_id"])
        path = root / "sources" / (paper["version"] + ".pdf")
        payload = path.read_bytes()
        retrieval = load(str(path) + ".retrieval.json")
        checks.append(result("fixed_pdf_bytes", sha(payload) == document["file_sha256"] == paper["sha256"]
                             and len(payload) == document["byte_count"], "固定版本PDF字节与保存文档一致；不是出版社真实性认证"))
        expected_pdf, expected_abs = "https://arxiv.org/pdf/" + paper["version"], "https://arxiv.org/abs/" + paper["version"]
        checks.append(result("version_and_recorded_acquisition", document["filename"] == paper["version"] + ".pdf"
                             and source["url"] == expected_abs and paper["version"] in source.get("versions", [])
                             and retrieval["requested_url"] == expected_pdf == retrieval["resolved_url"]
                             and retrieval["sha256"] == paper["sha256"] and retrieval["bytes"] == len(payload),
                             "核对历史官方URL、版本及取得指纹；离线评估不重新访问该URL"))
        pages = document["pages"]
        page_ok = all(p["number"] == i and sha(p["text"].encode("utf-8")) == p["text_sha256"]
                      for i, p in enumerate(pages, 1))
        whole_sha = sha(json.dumps([p["text"] for p in pages], ensure_ascii=False,
                                  separators=(",", ":")).encode("utf-8"))
        checks.append(result("stored_text_integrity", page_ok and whole_sha == document["text_sha256"], "全部保存页与整篇提取文字哈希"))
        fresh = extracted_pages(root, key)
        checks.append(result("pdf_to_reviewed_saved_pages", all(pages[n - 1]["text"] == text for n, text in fresh.items()),
                             "本轮从固定PDF重新提取相关页，与历史保存页逐字对照", basis=list(fresh)))
        notes = project["reading_notes"]
        notes_ok = bool(notes) and all(n["confirmed"] is True and n["origin"] == "user_attested"
            and exact_anchor(project, n["run_id"], n["source_id"], n.get("document_anchor")) for n in notes)
        checks.append(result("located_note_and_source_ownership", notes_ok, "同轮次、同来源、原句与Unicode偏移；同名S001不能跨来源借用"))
        checks.append(result("note_bibliographic_version", all(
            paper["version"] in n.get("bibliographic_snapshot", {}).get("versions", [])
            and n.get("bibliographic_snapshot", {}).get("url") == expected_abs for n in notes),
            "笔记内版本也须与相应论文一致，不能让同一题录的另一版背书"))
        by_id = {n["id"]: n for n in notes}
        snapshots, snapshot_ok = 0, True
        for proposal in project["workflow"]["proposals"]:
            for topic in proposal["payload"]["topics"]:
                for evidence in topic["evidence"]:
                    if evidence["relation"] not in ("supports", "limits"):
                        continue
                    snapshots += 1
                    snapshot = evidence["note_snapshot"]
                    note = by_id[evidence["note_id"]]
                    source_id = "lit_" + quote(note["run_id"], safe="").replace("_", "%5F") + "_" + quote(note["source_id"], safe="").replace("_", "%5F")
                    snapshot_ok &= (snapshot["note_id"] == note["id"] and evidence["source_id"] == source_id
                        and (snapshot["run_id"], snapshot["source_id"]) == (note["run_id"], note["source_id"])
                        and snapshot["note_sha256"] == sha(canonical(note))
                        and snapshot["content_sha256"] == sha(note["content"].encode("utf-8"))
                        and snapshot["document_anchor"] == note["document_anchor"]
                        and snapshot.get("bibliographic_snapshot") == note.get("bibliographic_snapshot")
                        and all(snapshot.get(field) == note.get(field) for field in
                                ("level", "locator", "checked_at", "origin", "confirmed")))
        checks.append(result("historical_evidence_snapshot_chain", snapshot_ok and snapshots > 0,
                             "独立重算确认笔记及快照，不把关联存在当作论断被支持", basis={"snapshots": snapshots}))
        human = load(root / "human-confirmation.json")
        checks.append(result("recorded_human_scope", "未声称通读论文" in human["reading_scope"]
                             and sha((root / "HUMAN-REVIEW.md").read_bytes()) == human["review_document_sha256"],
                             "作者只确认展示摘录；助手代录，不是独立专家审稿"))
        quotes = [n["document_anchor"]["quote"] for n in notes]
        coverage_checks = a_fragment_coverage([n["document_anchor"] for n in notes]) if key == "A" else {
            "metric_limitation_fragment_in_page_context": any("doesnotguaranteeanyaccuracy" in compact(q) for q in quotes),
            "equation_3_in_historical_quote": False}
        coverage = ("covers_both_stabilization_and_algorithm_steps" if key == "A" and all(coverage_checks.values())
                    else "insufficient_for_stabilization_and_algorithm_steps" if key == "A"
                    else "metric_limitation_requires_page_context_equation_and_guarantees_not_in_saved_quote")
        return {"case": key, "task": paper["task"], "technical_checks": checks,
                "technical_status": "pass" if all(x["status"] == "pass" for x in checks) else "fail",
                "historical_reading": {"note_count": len(notes), "quote_characters": [len(q) for q in quotes],
                    "pages": [n["document_anchor"]["page"] for n in notes], "coverage": coverage,
                    "coverage_checks": coverage_checks,
                    "scope": "用户声明的相关正文阅读；不是通读或独立认证"},
                "source_identity": paper["version"], "independent_papers_within_task": 1}
    except (KeyError, TypeError, ValueError, StopIteration, IndexError, OSError) as error:
        checks.append(result("malformed_or_missing_evidence", False, str(error)[:200]))
        return {"case": key, "task": paper["task"], "technical_checks": checks, "technical_status": "fail"}


def audit_calls(case_root, calls=None, audits=None):
    root = Path(case_root)
    calls = calls if calls is not None else load(root / "model-calls.json")
    checks, provider_statuses = [], Counter()
    for call in calls:
        try:
            record = audits[call["id"]] if audits is not None else load(root / "model-audit" / (call["id"] + ".json"))
            capture, saved = record["response_capture"], record["call"]
            provider_statuses[saved["status"]] += 1
            valid = (saved["request_id"] == call["request_id"] and saved["usage"] == call["usage"]
                     and sha(json.dumps(record["messages"], ensure_ascii=False, sort_keys=True).encode("utf-8")) == call["input_sha256"]
                     and sha(capture["text"].encode("utf-8")) == capture["saved_sha256"]
                     and capture["kind"] == "model_content")
            checks.append(result(call["id"], valid, "请求消息、模型返回文本和Request ID/用量关联；非完整HTTP报文"))
        except (KeyError, TypeError, OSError, ValueError) as error:
            checks.append(result(call.get("id", "unknown"), False, str(error)[:180]))
    return {"checks": checks, "status": "pass" if checks and all(c["status"] == "pass" for c in checks) else "fail",
            "historical_calls": len(calls), "new_model_calls": 0,
            "provider_record_statuses": dict(provider_statuses),
            "application_statuses": dict(Counter(c["status"] for c in calls)),
            "total_tokens": sum(c["usage"]["total_tokens"] for c in calls)}


def audit_frozen_inputs(case_root, paths):
    """Use the pre-existing manifest as a fixed benchmark pin, not a signature."""
    root = Path(case_root).resolve()
    raw = (root / "MANIFEST.json").read_bytes()
    checks = [result("historical_manifest_pin", sha(raw) == FROZEN_MANIFEST_SHA256,
                     "固定2026-10-23清单字节；本地基准版本固定，不构成外部认证")]
    if checks[0]["status"] != "pass":
        return {"status": "fail", "checks": checks}
    records = {e["path"]: e for e in json.loads(raw)["files"]}
    for path in paths:
        relative = path.relative_to(root).as_posix()
        entry = records.get(relative)
        body = path.read_bytes()
        checks.append(result(relative, bool(entry) and len(body) == entry["bytes"] and sha(body) == entry["sha256"],
                             "输入与历史基准清单一致；重算一组伪造内部哈希不能绕过此固定基准"))
    return {"status": "pass" if all(c["status"] == "pass" for c in checks) else "fail", "checks": checks}


def independent_math():
    """Analytical diagonal examples, independent of the application's NumPy code."""
    covariance = (10, 10, 1)  # A=diag(sqrt(10),sqrt(10),1), no rounding needed.
    captured, optimal_captured = covariance[2], max(covariance)
    bad_residual = max(covariance[:2])
    optimal_residual = sorted(covariance, reverse=True)[1]
    return {"A_nonzero_optimum": {"matrix": "diag(3,2,1)", "rank": 1, "best_spectral_residual": 2,
                "absolute_zero_residual_is_valid_acceptance": False},
            "A_grid": {"ranks": 2, "powers": 3, "families": 3, "seeds": 5, "configurations": 2 * 3 * 3 * 5,
                       "block_products_q0_q1_q2": [2 * q + 2 for q in range(3)]},
            "B_counterexample": {"matrix": "diag(sqrt(10),sqrt(10),1)", "rank": 1, "Z": "e3",
                "spectral_residual_squared": bad_residual, "optimal_spectral_residual_squared": optimal_residual,
                "captured_variance": captured, "optimal_captured_variance": optimal_captured,
                "per_vector_variance_error": abs(optimal_captured - captured),
                "wrong_projection_norm_squared": 0,
                "single_spectral_metric_certifies_pca": False,
                "proves_a_specific_randomized_algorithm_outputs_e3": False},
            "B_repeated_singular_value": {"u": "e1", "z": "e2", "both_variances": 10,
                "correct_per_vector_variance_error": 0, "angle_radians": math.pi / 2,
                "different_direction_alone_proves_pca_failure": False}}


def diagonal_pca(covariance_eigenvalues, selected_coordinate, epsilon=0.1):
    """Independent exact-coordinate diagnostic for A A^T, never an RSVD run."""
    if len(covariance_eigenvalues) < 2 or not 0 <= selected_coordinate < len(covariance_eigenvalues):
        raise ValueError("需要至少二维、有效单位坐标")
    if any(type(x) not in (int, float) or not math.isfinite(x) or x <= 0 for x in covariance_eigenvalues):
        raise ValueError("本诊断要求正定对角协方差")
    optimal = sorted(covariance_eigenvalues, reverse=True)
    residual = max(x for i, x in enumerate(covariance_eigenvalues) if i != selected_coordinate)
    variance = covariance_eigenvalues[selected_coordinate]
    return {"spectral_residual_squared": residual, "optimal_spectral_residual_squared": optimal[1],
            "captured_variance": variance, "optimal_captured_variance": optimal[0],
            "per_vector_variance_error": abs(optimal[0] - variance),
            "spectral_metric_pass": residual <= optimal[1] * (1 + epsilon) ** 2,
            "per_vector_metric_pass": abs(optimal[0] - variance) <= epsilon * optimal[1],
            "specific_algorithm_output_proved": False}


def model_judgment(payload, key):
    """Known-error rubric on structured historical output; not general NLP grading."""
    findings = []
    def flag(identifier, field, text, reason):
        findings.append({"id": identifier, "status": "requires_revision", "field": field,
                         "observed_text": text, "reason": reason})
    for index, topic in enumerate(payload.get("topics", [])):
        path = f"topics[{index}]"
        first = topic["first_validation"]
        success = first["success_signal"]
        if key == "A":
            for field, text in [("success_signal", success)] + [("stop_conditions", s) for s in topic["stop_conditions"]]:
                if re.search(r"1e[−-]10[（(]残差|残差\s*[>＞]\s*1e[−-]8", text):
                    flag("A_nonzero_rank_k_residual", path + "." + field, text,
                         "近似残差通常非零；diag(3,2,1)的最优rank1谱残差=2，不能用接近零作为普遍验收。")
            for step in first["steps"]:
                if "严格按相同矩阵访问次数" in step:
                    flag("A_unequal_access_budget", path + ".first_validation.steps", step,
                         "初始AΩ、q轮Aᵀ/A及压缩共2q+2次块乘；q=0/1/2为2/4/6。")
            joined = " ".join(first["steps"])
            if "k=10/20" in joined:
                for resource in topic["resources"]:
                    if re.search(r"45\s*组", resource):
                        flag("A_grid_count", path + ".resources", resource,
                             "2个k×3个q×3类谱×5种子=90配置；45漏计k维度，计时重复另计。")
            known = topic.get("known_work", "")
            if isinstance(known, str) and any(s in known for s in ("未量化", "未提供在线", "现有文献多")):
                flag("A_unread_prior_work_claim", path + ".known_work", known,
                     "相关两页和短摘录不能支持全文或领域不存在某工作/收益量化的判断；标未评估。")
        else:
            for field, text in [("steps", s) for s in first["steps"]]:
                if "Z^T u_i" in text and "范数" in text:
                    flag("B_wrong_per_vector_formula", path + ".first_validation." + field, text,
                         "式(3)比较uᵢᵀAAᵀuᵢ与zᵢᵀAAᵀzᵢ的绝对差，不是投影范数或夹角。")
            for field, text in [("known_work", topic.get("known_work", ""))] + [("steps", s) for s in first["steps"]]:
                if isinstance(text, str) and ("原文图1是人工构造" in text or "复现原文图1所示谱平台矩阵" in text):
                    flag("B_figure1_dataset_misidentification", path + "." + field, text,
                         "原文图1是SNAP/AMAZON0302数据；小矩阵诊断不是该实验复现。")
            if ("图1" in success and any(s in success for s in ("稳定识别", "告警位置", "触发"))
                    or "谱残差达标但" in success):
                flag("B_presupposed_algorithm_failure", path + ".first_validation.success_signal", success,
                     "逻辑上存在坏Z，不等于此随机算法/测试数据必定产生坏Z；不能预设算法失败为协议验收。")
    return {"status": "requires_revision" if findings else "not_flagged_by_limited_rubric",
            "findings": findings, "not_flagged_does_not_mean_correct": True}


def slice_anchor(document, page_number, start_marker, end_marker):
    page = document["pages"][page_number - 1]
    text = page["text"]
    start = text.index(start_marker)
    end = text.index(end_marker, start)
    while end > start and text[end - 1].isspace():
        end -= 1
    return {"document_id": document["id"], "page": page_number, "start": start, "end": end,
            "quote": text[start:end], "file_sha256": document["file_sha256"], "page_sha256": page["text_sha256"]}


def make_revision(case_root):
    project = load(Path(case_root) / "A/project.json")
    document = project["paper_documents"][0]
    fresh = extracted_pages(case_root, "A")
    if (document["file_sha256"] != PAPERS["A"]["sha256"]
            or any(document["pages"][n - 1]["text"] != text for n, text in fresh.items())):
        raise ValueError("修正版不得依据与固定原PDF不一致的保存文字生成")
    return {"schema": "research-case-A-review-revision-v1", "origin": "current_assistant_scope_correction",
            "new_model_call": False, "independent_expert_certification": False, "automatically_accepted": False,
            "source_version": PAPERS["A"]["version"], "run_id": document["run_id"], "source_id": document["source_id"],
            "anchors": [
                {"role": "stabilization_rationale", "anchor": slice_anchor(document, 26, "Remark 4.3. Unfortunately", "4.6.")},
                {"role": "algorithm_steps", "anchor": slice_anchor(document, 27, "Algorithm 4.4:", "The ﬁrst step")},
            ],
            "protocol": {"ranks": [10, 20], "powers": [0, 1, 2],
                "families": ["exponential", "slow_decay", "plateau_tail"], "matrix_and_sampling_seeds": [0, 1, 2, 3, 4],
                "oversampling": 10, "configuration_count": 90, "timing_repeats_per_configuration": 3,
                "orthogonalize_after_each_multiply": True, "error_reference": "same_matrix_truncated_exact_svd",
                "absolute_zero_residual_required": False, "block_products": "2q+2", "same_budget_claim": False,
                "unread_prior_work_claims": [], "paper_proves_hardware_speedup": False,
                "formal_90_configuration_experiment_executed": False,
                "stopping_rules": ["正交性或最优残差参考不一致先停下修实现", "耗时差异小于波动时报告不确定",
                                   "无稳定收益时报告负结果，不要求必须加速"],
                "basis_scope": "原文片段支持正交化实现；参数网格、1周计划及验收阈值是自定协议，不是论文结论"}}


def revision_judgment(revision, case_root):
    project = load(Path(case_root) / "A/project.json")
    checks = []
    protocol = revision.get("protocol", {})
    anchors = revision.get("anchors", [])
    roles = {item.get("role"): item.get("anchor") for item in anchors}
    valid = revision.get("source_version") == PAPERS["A"]["version"]
    fresh = extracted_pages(case_root, "A")
    document = project["paper_documents"][0]
    valid &= document["file_sha256"] == PAPERS["A"]["sha256"] and all(
        document["pages"][n - 1]["text"] == text for n, text in fresh.items())
    valid &= all(exact_anchor(project, revision.get("run_id"), revision.get("source_id"), item.get("anchor")) for item in anchors)
    checks.append(result("revision_version_and_exact_anchors", valid and bool(anchors), "固定版本、原句、页码、偏移、文件及页哈希"))
    coverage = a_fragment_coverage([item.get("anchor", {}) for item in anchors])
    complete = all(coverage.values()) and set(roles) == {"stabilization_rationale", "algorithm_steps"}
    checks.append(result("revision_scientific_support_coverage", complete,
                         "稳定性理由和实际QR步骤都必须出现在定位片段；仅有Algorithm4.4指针不够", basis=coverage))
    grid = 1
    for field in ("ranks", "powers", "families", "matrix_and_sampling_seeds"):
        values = protocol.get(field, [])
        grid *= len(set(values)) if isinstance(values, list) else 0
    checks.append(result("revision_grid_count", grid == protocol.get("configuration_count") == 90,
                         "计数包含目标秩维度，计时重复不是新的独立配置", basis={"computed": grid}))
    checks.append(result("revision_baseline_and_cost", protocol.get("orthogonalize_after_each_multiply") is True
        and protocol.get("error_reference") == "same_matrix_truncated_exact_svd"
        and protocol.get("absolute_zero_residual_required") is False
        and protocol.get("block_products") == "2q+2" and protocol.get("same_budget_claim") is False,
        "正交化、非零参考残差与不同q实际块乘预算分别记录"))
    checks.append(result("revision_scope_and_stop", bool(protocol.get("stopping_rules"))
        and protocol.get("unread_prior_work_claims") == [] and protocol.get("paper_proves_hardware_speedup") is False
        and protocol.get("formal_90_configuration_experiment_executed") is False
        and revision.get("origin") == "current_assistant_scope_correction" and revision.get("new_model_call") is False
        and revision.get("independent_expert_certification") is False and revision.get("automatically_accepted") is False,
        "保留负结果/停止条件；不伪称新调用、正式实验、人工独立认证或已接受选题"))
    return {"status": "pass_within_explicit_rubric" if all(c["status"] == "pass" for c in checks) else "requires_revision",
            "checks": checks, "scope": "本轮制作助手纠偏，须交研究者和独立审阅者复核"}


def manual_protocol_judgment(text, key):
    """Explicit presence/scope checks; does not certify every natural-language claim."""
    if key == "A":
        rules = [("A_reference_and_orthogonality", all(s in text for s in ("精确", "正交性", "最优"))),
                 ("A_count_and_budget", "90" in text and "2q+2" in text and "不把不同q称为同预算" in text),
                 ("A_negative_results_and_status", "保留负结果" in text and "90组正式实验" in text and "尚未完成" in text)]
    else:
        rules = [("B_reject_single_metric", "停止推进“单一残差足以验收”" in text),
                 ("B_variance_and_degeneracy", "逐分量" in text and "方向不唯一" in text),
                 ("B_no_algorithm_failure_overclaim", "不证明某个随机SVD算法一定输出" in text and "不是原文真实数据实验" in text)]
    checks = [result(i, ok, "限定规则检查；仍需人工逐项审阅") for i, ok in rules]
    return {"status": "pass_within_explicit_rubric" if all(c["status"] == "pass" for c in checks) else "requires_revision", "checks": checks}


def relative_spectral_lower_bound(singular_values, rank):
    """Sorted nonnegative singular spectrum, 0<=rank<dimension, spectral norm."""
    if (not singular_values or type(rank) is not int or not 0 <= rank < len(singular_values)
            or any(type(x) not in (int, float) or not math.isfinite(x) or x < 0 for x in singular_values)
            or singular_values[0] <= 0 or list(singular_values) != sorted(singular_values, reverse=True)):
        raise ValueError("需要降序非负奇异值、非零矩阵及有效近似秩")
    return singular_values[rank] / singular_values[0]


def randomized_svd_budget(power, width):
    if type(power) is not int or type(width) is not int or power < 0 or width < 1:
        raise ValueError("q应为非负整数、块宽应为正整数")
    return {"range_finder_blocks": 2 * power + 1, "with_compression_blocks": 2 * power + 2,
            "width": width, "with_compression_vector_products": (2 * power + 2) * width}


def ordered_singular_ratio(upper, lower):
    if (type(upper) not in (int, float) or type(lower) not in (int, float)
            or not math.isfinite(upper) or not math.isfinite(lower) or not upper >= lower > 0):
        raise ValueError("排序奇异值要求sigma_k >= sigma_(k+1) > 0；零分母另行处理")
    return upper / lower


def pca_convention(m, n, k, residual_side, covariance_side):
    if (any(type(x) is not int for x in (m, n, k)) or not 1 <= k < min(m, n)
            or residual_side not in ("left", "right") or covariance_side not in ("left", "right")):
        raise ValueError("需要正整数矩阵形状、截断秩及明确左右约定")
    z_rows = m if residual_side == "left" else n
    covariance_rows = m if covariance_side == "left" else n
    return {"A_shape": [m, n], "Z_shape": [z_rows, k], "covariance_shape": [covariance_rows, covariance_rows],
            "shape_compatible": z_rows == covariance_rows,
            "convention_consistent": residual_side == covariance_side,
            "correct_residual": "ZZ^T A" if residual_side == "left" else "A ZZ^T",
            "correct_covariance": "A A^T" if residual_side == "left" else "A^T A"}


def fresh_task_rules(payload, key):
    """Post-hoc narrow recognizers + explicit mathematics, never a general parser.

    These recognizers target observed trial wording. Unmatched wording requires
    manual transcription; an empty list does not mean any scientific pass.
    """
    findings = []
    for i, topic in enumerate(payload.get("topics", [])):
        first = topic["first_validation"]
        joined = " ".join(first["steps"])
        path = f"topics[{i}]"
        if key == "A":
            if "误差≤1e−2" in first["baseline"] and "QQᵀA" in joined and "平台" in joined:
                spectrum = [1] * 25 + [0.1] * (192 - 25)
                findings.append({"id": "A_unattainable_plateau_spectral_threshold", "field": path + ".first_validation.baseline",
                    "observed_text": first["baseline"], "status": "requires_revision",
                    "premise_scope": "给定现有plateau_tail脚本：25个奇异值1，其余0.1；非所有可能的自定义平台谱",
                    "analytic": {"rank10_relative_spectral_lower_bound": relative_spectral_lower_bound(spectrum, 10),
                                 "range_width20_lower_bound": relative_spectral_lower_bound(spectrum, 20), "claimed_threshold": 0.01},
                    "reason": "rank10甚至Q宽20都不足以覆盖25个单位奇异值方向；相对谱残差至少1，不能用0.01验收或据此诊断QR错误。"})
            question = compact(topic["question"])
            if "访问3次" in question and "访问6次" in question and "强制统一" in question:
                findings.append({"id": "A_contradictory_equal_access_budget", "field": path + ".question",
                    "observed_text": topic["question"], "status": "requires_revision",
                    "analytic": {"claimed_blocks": [3, 6], "literal_counts_equal": False,
                                 "standard_q0": randomized_svd_budget(0, 20), "standard_q2": randomized_svd_budget(2, 20)},
                    "reason": "3次与6次并不相等；标准完整随机SVD的q0/q2为2/6次，重复AΩ也不自动构成定义完整的等预算算法。"})
        else:
            for field, text in (("question", topic["question"]), ("success_signal", first["success_signal"]),
                                ("potential_difference", topic["potential_difference"])):
                normalized = compact(text).translate(str.maketrans("₁₂₃", "123")).replace("_", "").replace("{", "").replace("}", "")
                matches = re.findall(r"σ(?:k|2)/σ(?:k\+1|3)([<＜=])(0\.\d+)", normalized)
                if matches:
                    findings.append({"id": "B_ordered_singular_ratio_below_one", "field": path + "." + field,
                        "observed_text": text, "status": "requires_revision",
                        "analytic": {"domain": "sigma_k >= sigma_(k+1) > 0", "minimum_ratio": 1,
                                     "specified_family_ratio_min": ordered_singular_ratio(1, 0.9),
                                     "specified_family_ratio_max": ordered_singular_ratio(1, 0.1)},
                        "reason": "按已声明的降序奇异值比，<0.5、<0.3或=0.23均不可达；若改用相对间隙需显式重定义并重设阈值。"})
            normalized_steps = compact(joined)
            if "AZZ^T" in joined and "A A^T" in joined and "Z^T A" in joined:
                findings.append({"id": "B_mixed_left_right_pca_convention", "field": path + ".first_validation.steps",
                    "observed_text": joined, "status": "requires_revision",
                    "analytic": pca_convention(4, 3, 1, "right", "left"),
                    "reason": "AZZ^T使用右子空间Z，而Z^T AA^T Z、Z^T A使用左子空间；方阵掩盖形状错误，矩形4x3时不兼容。"})
    return {"status": "requires_revision" if findings else "manual_review_required",
            "rules_version": "2026-11-20-posthoc-math-v2", "findings": findings,
            "coverage": "本轮看到错误后新增的有限任务规则；不是盲测，不认证未命中的内容"}


def reassess_fresh_trials(output_root):
    root = Path(output_root)
    records = []
    for key, relative in (("A", "live-repair-A/A-trial.json"), ("B", "live-trials/B-trial.json")):
        path = root / relative
        raw = path.read_bytes()
        trial = json.loads(raw)
        context = json.loads(next(m["content"] for m in trial["messages"] if m["role"] == "user").split("\n", 1)[1])
        note = context["reading_notes"][0]
        claim_reviews = []
        for i, topic in enumerate(trial["payload"]["topics"]):
            for j, evidence in enumerate(topic["evidence"]):
                if key == "A" and evidence["relation"] == "supports":
                    verdict = "exceeds_bound_52_character_excerpt"
                    why = "历史锚点只支持推荐实现位置；稳定性、QR机制属于助手补读，不得借旧note_id包装成新的用户确认依据。"
                elif key == "B" and evidence["relation"] == "supports":
                    verdict = "limited_metric_warning_supported_with_page_context"
                    why = "只声明谱范数低秩误差不能单独保证分量方差，与历史短句及原页上下文一致；不支持算法保证或任意阈值。"
                else:
                    verdict = "not_scientific_support_background_or_unverified_lead"
                    why = "该等级不构成科研支撑；原文没有实现/没有硬件验证等否定性断言未被短摘录核实，仍需删去或标未评估。"
                claim_reviews.append({"field": f"payload.topics[{i}].evidence[{j}]", "relation": evidence["relation"],
                    "claim": evidence["claim"], "note_id": evidence.get("note_id"), "verdict": verdict, "reason": why})
        manual = ([
            {"id": "A_missing_paired_qr_control", "field": "payload.topics[1].first_validation",
             "reason": "仅比较都已QR的q1/q2，不能归因于插入QR的效果；kappa(Q)理论上约1，也无q2正交误差应优于q1一个数量级的依据。需要相同A/Omega、固定q的有/无稳定化配对对照。"},
            {"id": "A_unread_full_paper_negatives", "field": "payload.topics[*].known_work",
             "reason": "未报告CPU耗时/未验证缓存等全文或领域否定断言超出两页阅读范围；需删除或标未评估。"},
            {"id": "A_memory_attribution_not_measured", "field": "payload.topics[2].first_validation",
             "reason": "分段wall time或psutil一般内存统计不能独立分解计算与访存瓶颈；没有具体计数器及测量协议时保留manual，不自动断定访存占比。"},
        ] if key == "A" else [
            {"id": "B_rank_and_reference_undefined", "field": "payload.topics[0].first_validation",
             "reason": "3x3却计算i=1,2,3，未明确k；k<3没有3个zi，k=3失去截断/尾部谱隙意义。应明确k与精确SVD参考，不以有限幂迭代代替真值。"},
            {"id": "B_variance_metric_is_custom_relative_variant", "field": "payload.topics[0].metrics",
             "reason": "相对方差误差可作为自定指标，但不是原文式(3)的epsilon*sigma_(k+1)^2绝对误差界；必须分别命名。"},
            {"id": "B_prior_work_absence_unassessed", "field": "payload.topics[2].known_work",
             "reason": "未提供实现/当前生态缺接口不由89字符或本轮有限阅读支持；原文是否有上界也不是未决事实，相关页已给式(3)及主定理说明。"},
        ])
        records.append({"case": key, "trial_path": relative, "trial_sha256": sha(raw),
            "request_id": trial["call"]["request_id"], "recorded_contract_passed": trial["contract_passed"],
            "recorded_limited_rule_findings_unchanged": trial.get("bounded_scientific_rule_findings", []),
            "new_user_reading_confirmations": False, "bound_quote_characters": len(note["document_anchor"]["quote"]),
            "claim_content_review": claim_reviews, "new_bounded_math_rules": fresh_task_rules(trial["payload"], key),
            "additional_manual_review_findings": manual,
            "fulltext_or_new_experiment_claim_in_revision_note": "未发现通读或已完成新实验的明确声称；科学内容仍有以上错误",
            "configuration_count_review": ("题干参数隐含2*3*3*5=90；无45计数，但首轮q0/1/2*3谱是9配置，正式90未运行。" if key == "A" else "不涉及A的90配置；B需先明确k、构造数及可达谱隙区间。"),
            "content_review_verdict": "requires_revision_not_accepted"})
    return {"schema": "fresh-trial-reassessment-v2", "reviewed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rules_version": "2026-11-20-posthoc-math-v2",
        "origin": "current_assistant_primary_source_and_analytic_review", "not_independent_human_expert_certification": True,
        "new_model_calls_in_this_review": 0, "automatic_acceptance": False, "new_user_reading_confirmations": False,
        "method": "先看本轮错误再新增有限规则及解析断言；是事后规则开发，不是盲测或模型提升证明。",
        "primary_sources": ["https://arxiv.org/abs/0909.4061v2", "https://arxiv.org/abs/1504.05477v4",
            "https://scikit-learn.org/stable/modules/generated/sklearn.decomposition.TruncatedSVD.html"],
        "evaluator_sha256": sha(Path(__file__).read_bytes()), "trials": records,
        "summary": {"reviewed_fresh_outputs": 2, "recorded_empty_rule_findings": 2,
                    "content_reviews_requiring_revision": 2, "structure_pass_is_not_judgment_reliability": True}}


def evaluate(case_root=DEFAULT_CASES):
    root = Path(case_root).resolve()
    cases = [audit_case(root, key) for key in PAPERS]
    judgments = []
    for key in PAPERS:
        project = load(root / key / "project.json")
        for proposal in project["workflow"]["proposals"]:
            judgments.append({"case": key, "artifact": proposal["id"], "artifact_kind": "historical_model_proposal",
                "application_review_status": proposal["status"], "model_call_id": proposal["model_call_id"],
                "structure_validation": "historically_passed", **model_judgment(proposal["payload"], key)})
        path = key + ("/EXECUTION-PLAN.md" if key == "A" else "/NARROWING-DECISION.md")
        judgments.append({"case": key, "artifact": path, "artifact_kind": "historical_assistant_refined_human_authorized_protocol",
                          **manual_protocol_judgment((root / path).read_text(encoding="utf-8"), key)})
    judgments.append({"case": "B", "artifact": "B/NARROWING-DECISION.md:原目标",
        "artifact_kind": "historical_original_single_metric_goal", "status": "refuted_by_analytic_counterexample",
        "claim": "仅凭谱范数重构残差近优即可验收PCA分量质量",
        "counterexample": diagonal_pca([10, 10, 1], 2),
        "scope": "否定一般蕴涵；没有证明任何具体随机SVD会输出e3"})
    revision = make_revision(root)
    calls = audit_calls(root)
    inputs = sorted({root / "model-calls.json", root / "human-confirmation.json", root / "HUMAN-REVIEW.md",
                     root / "A/project.json", root / "B/project.json", root / "A/EXECUTION-PLAN.md", root / "B/NARROWING-DECISION.md",
                     *list((root / "sources").glob("*")), *list((root / "model-audit").glob("*.json"))})
    report = {"schema": "research-case-two-axis-evaluation-v1", "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "rubric_version": "2026-11-20-task-specific-v1", "evaluator_sha256": sha(Path(__file__).read_bytes()),
        "runtime": {"python": platform.python_version(), "pypdf": version("pypdf")},
        "mode": "offline_replay_of_historical_real_artifacts_plus_current_assistant_revision", "new_model_calls": 0,
        "new_formal_experiments": 0, "independent_expert_certification": False,
        "rubric_origin": "Current code-review assistant, explicitly task-specific analytical checks and primary-page reading; not an external expert study",
        "primary_sources": [{"case": k, "url": "https://arxiv.org/abs/" + p["version"],
            "version": p["version"], "pdf_sha256": p["sha256"], "actual_read_pages": list(p["pages"]),
            "scope": "Relevant pages only; no full-paper correctness or novelty review"} for k, p in PAPERS.items()],
        "evidence_reliability": cases, "historical_model_audit": calls,
        "frozen_input_integrity": audit_frozen_inputs(root, inputs), "judgment_reasonableness": judgments,
        "current_A_revision": revision_judgment(revision, root), "independent_analytical_checks": independent_math(),
        "summary": {"real_tasks": 2, "distinct_papers_total": 2,
            "technical_case_passes": sum(c["technical_status"] == "pass" for c in cases),
            "historical_structurally_passed_proposals": sum(j["artifact_kind"] == "historical_model_proposal" for j in judgments),
            "historical_model_proposals_requiring_revision": sum(j["artifact_kind"] == "historical_model_proposal" and j["status"] == "requires_revision" for j in judgments),
            "historical_protocols_passing_limited_rubric": sum(j["artifact_kind"] != "historical_model_proposal" and j["status"] == "pass_within_explicit_rubric" for j in judgments),
            "not_a_population_accuracy_or_user_effect_estimate": True},
        "limitations": ["规则覆盖已列出的错误类别，不是通用语义判真；未命中仍待人工审阅。",
            "哈希与来源隔离检查不证明出版社认证、历史阅读事实或科学正确。",
            "两篇论文每任务各一来源，多条草案不是独立来源或独立科研任务。",
            "新的A证据来自本轮实际补读；不回写旧笔记，不伪称历史模型曾见这些片段。",
            "模型证据与人工协议由同一制作过程产生；外部盲审、真实用户对照研究未完成。"],
        "input_files": [{"path": p.relative_to(root).as_posix(), "bytes": p.stat().st_size, "sha256": sha(p.read_bytes())} for p in inputs]}
    return report, revision


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case-root", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=REPO / "output/expert-review-evaluation/20261120")
    parser.add_argument("--fresh-review", action="store_true", help="Review already saved live trials; never request a model or overwrite v1 results")
    args = parser.parse_args()
    root, out = args.case_root.resolve(), args.output.resolve()
    if out.is_relative_to(root):
        parser.error("输出不得写入历史真实案例目录")
    if args.fresh_review:
        report = reassess_fresh_trials(out)
        (out / "fresh-reassessment.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report["summary"], ensure_ascii=False))
        return 0
    report, revision = evaluate(root)
    out.mkdir(parents=True, exist_ok=True)
    (out / "evaluation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "A-revision.json").write_text(json.dumps(revision, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"output": str(out), **report["summary"], "new_model_calls": 0}, ensure_ascii=False))
    return 0 if (all(c["technical_status"] == "pass" for c in report["evidence_reliability"])
                 and report["historical_model_audit"]["status"] == "pass"
                 and report["frozen_input_integrity"]["status"] == "pass"
                 and report["current_A_revision"]["status"] == "pass_within_explicit_rubric") else 1


if __name__ == "__main__":
    raise SystemExit(main())
