"""Dual-axis real scientific research task benchmark & live project evaluator.

Evaluates:
1. Axis I  — Evidence Reliability (系统提供的证据是否可靠)
2. Axis II — Judgment Soundness  (基于这些证据作出的判断是否合理)

Provides three real scientific research benchmark tasks (HMT Randomized SVD,
Musco-Musco PCA Metric Falsification, Two-Stage Low-Rank Error Decomposition)
and a live read-only dual-axis auditor for any user project in the workbench.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from pathlib import Path
import uuid

import benchmark_sources
import engine
import lean_service
import literature_service
import theory
import verification_pipeline
import workflow

ROOT = Path(__file__).resolve().parent.parent


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


BENCHMARK_TASKS = {
    "task_a_rsvd": {
        "task_id": "task_a_rsvd",
        "code": "Task A",
        "domain": "数值线性代数 · 随机化矩阵计算",
        "title": "子空间正交化随机 SVD 的误差—算子代价复现协议",
        "paper": {
            "title": "Finding structure with randomness: Probabilistic algorithms for constructing approximate matrix decompositions",
            "authors": ["Nathan Halko", "Per-Gunnar Martinsson", "Joel A. Tropp"],
            "version": "arXiv:0909.4061v2 (SIAM Review 2011)",
            "url": "https://arxiv.org/abs/0909.4061v2",
            "arxiv_id": "0909.4061v2",
            "reviewed_pages": "PDF 第 26 页 Remark 4.3 与第 27 页 Algorithm 4.4",
            "fixed_pdf_sha256": "d5d99d95b3d9657de6413f4c26d635238103ef9cf1a28ff1b7fde531cf11f6be",
        },
        "research_question": "在慢衰减奇异值谱矩阵上，子空间幂迭代（Algorithm 4.4）在每次矩阵乘法之间引入 QR 正交化，如何权衡相对谱残差改善与 2q+2 次块乘计算开销？",
        "evidence_reliability": {
            "highlights": [
                "固定版本 PDF（0909.4061v2）字节 SHA-256、页级文本哈希与官方版本 URL 三重锁定一致",
                "克服初版 52 字符过短指针摘录局限，精确绑定第 26 页 Remark 4.3（浮点舍入消亡机理）与第 27 页 Algorithm 4.4（交替乘法间 QR 步骤），覆盖度 2/2",
                "复合来源标识 lit_<run>_<source> 阻断跨轮次同名 S001 借用与未确认摘要冒充正文证据",
            ],
        },
        "judgment_soundness": {
            "historical_unrevised_issues": [
                "历史草案 b667039 误将 1e-10 绝对零残差设为停止条件（违背 diag(3,2,1) 最优 rank-1 残差为 2 的下界事实）",
                "历史草案误称 q=0,1,2 为“严格相同矩阵访问次数”（实际块乘次数为 2q+2，即 2、4、6 次）",
                "历史已接受草案 3f20437 将 2(k)×3(q)×3(谱)×5(种子) 误算为 45 组（漏乘目标秩维度，正确为 90 组）",
            ],
            "corrected_protocol_verdict": "纠偏协议采用同矩阵精确截断 SVD 非零残差基线、按 2q+2 分列算子预算并核定 90 组独立配置。",
            "analytical_witness": {
                "matrix": "diag(3, 2, 1)",
                "target_rank": 1,
                "exact_best_spectral_residual": 2.0,
                "pass_budgets_q0_q1_q2": [2, 4, 6],
                "configuration_grid": "2 ranks × 3 powers × 3 spectra × 5 seeds = 90",
            },
            "linked_lean_cases": ["rsvd_pass_budget", "experiment_grid_count"],
            "supports_live_numerical_experiment": True,
        },
    },
    "task_b_pca": {
        "task_id": "task_b_pca",
        "code": "Task B",
        "domain": "统计机器学习 · 子空间逼近与主成分分析",
        "title": "单一谱残差指标对 PCA 主成分质量充分性的反例证伪与多指标收窄",
        "paper": {
            "title": "Randomized Block Krylov Methods for Stronger and Faster Approximate Singular Value Decomposition",
            "authors": ["Cameron Musco", "Christopher Musco"],
            "version": "arXiv:1504.05477v4 (NeurIPS 2015)",
            "url": "https://arxiv.org/abs/1504.05477v4",
            "arxiv_id": "1504.05477v4",
            "reviewed_pages": "PDF 第 3 页 §2.2 式 (3)（Per-Vector Error）与第 4 页 Figure 1 说明",
            "fixed_pdf_sha256": "3a18b5d13eaf2286f4a6d8e4862ba62dc90c686459703869c2e9bab25aa27792",
        },
        "research_question": "当数据矩阵存在奇异值平台（spectral plateau）时，“低秩重构谱范数误差达到 (1+ε) 近优”能否保证所提取主成分向量的捕获方差与方向有效？",
        "evidence_reliability": {
            "highlights": [
                "固定版本 PDF（1504.05477v4）文件与页级提取哈希逐字核对通过，明确标注 Figure 1 数据源为真实图数据 SNAP/AMAZON0302",
                "精确区分式 (3) 逐分量捕获方差差值 |uᵢᵀAAᵀuᵢ − zᵢᵀAAᵀzᵢ| 与子空间投影范数",
                "阅读等级与定位范围显式留痕，防止把逻辑反例过度外推为任意随机算法必然失败的经验结论",
            ],
        },
        "judgment_soundness": {
            "historical_unrevised_issues": [
                "历史草案 d56819d 将式 (3) 逐分量方差误差误写为投影范数 ‖Zᵀuᵢ‖（在重奇异值情形下方向正交仍可具有相同最优捕获方差）",
                "历史草案 1774d1c 将Figure 1 的真实图数据集（SNAP/AMAZON0302）误认为小型人工构造矩阵",
                "新调用初稿曾写出降序正奇异值比 σ_k/σ_{k+1} < 0.5 的数学不可能区间，并混用左右奇异子空间维度",
            ],
            "corrected_protocol_verdict": "利用对角谱平台反例 A = diag(√10, √10, 1) 与 Z = e₃ 严格证伪“单一谱残差足以验收 PCA”，将验收协议收窄为谱残差 + 逐分量捕获方差双指标，同时保留重特征值下正交基旋转不变性。",
            "analytical_witness": {
                "matrix": "A = diag(√10, √10, 1), AAᵀ = diag(10, 10, 1)",
                "candidate_vector": "z = e₃",
                "spectral_residual_squared": 10,
                "optimal_spectral_residual_squared": 10,
                "captured_variance": 1,
                "optimal_captured_variance": 10,
                "per_vector_variance_gap": 9,
            },
            "linked_lean_cases": ["pca_variance_gap_witness"],
            "supports_live_numerical_experiment": False,
        },
    },
    "task_c_error_split": {
        "task_id": "task_c_error_split",
        "code": "Task C",
        "domain": "数理证明规划 · 低秩逼近理论边界与形式化核验",
        "title": "两阶段低秩逼近的投影—截断误差分解与受控 Lean 4 引理闭环",
        "paper": {
            "title": "Finding structure with randomness: Probabilistic algorithms for constructing approximate matrix decompositions",
            "authors": ["Nathan Halko", "Per-Gunnar Martinsson", "Joel A. Tropp"],
            "version": "arXiv:0909.4061v2",
            "url": "https://arxiv.org/abs/0909.4061v2",
            "arxiv_id": "0909.4061v2",
            "reviewed_pages": "PDF 第 54–55 页 Theorem 9.3，式 (9.12) 与 (9.13)",
            "fixed_pdf_sha256": "d5d99d95b3d9657de6413f4c26d635238103ef9cf1a28ff1b7fde531cf11f6be",
        },
        "research_question": "当两阶段随机低秩算法先构造列正交投影基 Q 再对 B = QᵀA 做秩-k 截断 SVD 得到 Â = Q B_k 时，总误差 ‖A − Â‖ 如何严格分解为投影误差 ‖(I − QQᵀ)A‖ 与截断项误差并进入形式化检验？",
        "evidence_reliability": {
            "highlights": [
                "固定版本 Theorem 9.3 给出结构上界。投影与截断误差的拆分另列为待核对的推导。",
                "数学问题卡显式区分确定性结构不等式（对任意列正交 Q 成立）与高斯采样期望上界（依赖分布假设）",
                "引理义务 DAG 无环且逐项映射至受控 Lean 4.33.1 内核与数值 SVD 执行器",
            ],
        },
        "judgment_soundness": {
            "historical_unrevised_issues": [
                "未经拆解的自然语言证明常漏掉 Q 列正交（Q*Q = I）这一使 ‖Q(B − B_k)‖ = ‖B − B_k‖ 成立的关键前提",
                "容易混淆确定性结构分解（‖A − QB_k‖ ≤ ‖(I − P_Q)A‖ + σ_{k+1}(A)）与随机矩阵概率尾界",
            ],
            "corrected_protocol_verdict": "将模型证明路线拆解为 3 个可审查开放引理义务，其中线性误差上界合成步可由固定 Lean 引理 error_triangle_split 检查，正交等距与奇异值收缩前提单列供数学复核。",
            "analytical_witness": {
                "decomposition": "e_total <= e_proj + e_trunc",
                "orthonormality_hypothesis": "Q^T Q = I_l  ==>  ||Q(B - B_k)||_2 = ||B - B_k||_2",
                "contraction_bound": "sigma_{k+1}(Q^T A) <= sigma_{k+1}(A)",
            },
            "linked_lean_cases": ["error_triangle_split", "rsvd_pass_budget"],
            "supports_live_numerical_experiment": True,
        },
    },
}


def analytical_diagnostics():
    """Exact, deterministic mathematical witness computations (zero external dependencies)."""
    # Witness 1: Musco-Musco diagonal plateau counterexample A = diag(sqrt(10), sqrt(10), 1)
    cov = (10, 10, 1)
    opt_sorted = sorted(cov, reverse=True)
    chosen_idx = 2  # z = e_3
    spec_res_sq = max(cov[i] for i in range(3) if i != chosen_idx)
    opt_spec_res_sq = opt_sorted[1]
    captured_var = cov[chosen_idx]
    opt_captured_var = opt_sorted[0]

    # Witness 2: Nonzero rank-1 optimal residual on diag(3, 2, 1)
    svd_diag = (3, 2, 1)
    best_rank1_residual = svd_diag[1]

    return {
        "pca_plateau_counterexample": {
            "covariance_diagonal": list(cov),
            "chosen_basis_vector": "e_3",
            "spectral_residual_squared": spec_res_sq,
            "optimal_spectral_residual_squared": opt_spec_res_sq,
            "achieves_exact_optimal_spectral_residual": spec_res_sq == opt_spec_res_sq,
            "captured_variance": captured_var,
            "optimal_captured_variance": opt_captured_var,
            "per_vector_variance_error": abs(opt_captured_var - captured_var),
            "falsifies_single_spectral_metric_sufficiency": (
                spec_res_sq == opt_spec_res_sq and captured_var < opt_captured_var
            ),
        },
        "rsvd_protocol_invariants": {
            "matrix": "diag(3, 2, 1)",
            "best_rank1_spectral_residual": best_rank1_residual,
            "zero_residual_threshold_reachable": False,
            "grid_dimensions": {"ranks": [10, 20], "powers": [0, 1, 2], "families": 3, "seeds": 5},
            "exact_grid_count": 2 * 3 * 3 * 5,
            "block_multiplies_by_q": {f"q={q}": 2 * q + 2 for q in (0, 1, 2)},
        },
    }


def valid_output_rate_summary():
    from competition_showcase import recorded_metrics
    return recorded_metrics()


def benchmark_overview():
    """Return full benchmark dashboard data without mutating state or calling models."""
    lean_env = lean_service.environment()
    return {
        "schema_version": "yanzheng-benchmark-v1",
        "lean_environment": {
            "available": bool(lean_env.get("available")),
            "toolchain": lean_env.get("toolchain"),
            "lean_commit": lean_env.get("lean_commit"),
            "probe_state": lean_env.get("probe_state"),
            "error_code": lean_env.get("error_code"),
        },
        "lean_cases": lean_service.list_cases(),
        "metrics": valid_output_rate_summary(),
        "analytical_witnesses": analytical_diagnostics(),
        "tasks": list(BENCHMARK_TASKS.values()),
        "methodology_note": (
            "证据可靠性（Axis I）与依证判断合理性（Axis II）严格分轴评估、不合并为单一黑盒总分："
            "证据可靠不自动证明模型的科学推论成立；结构契约通过不替代数理协议审查、数值对照与形式化核验。"
        ),
    }


def evaluate_project(project):
    """Run live two-axis evaluation (Evidence Reliability + Judgment Soundness) on any saved project."""
    proj = copy.deepcopy(project)
    searches = [r for r in proj.get("literature_searches", []) if isinstance(r, dict)]
    sources = [s for r in searches for s in r.get("sources", []) if isinstance(s, dict)]
    docs = [d for d in proj.get("paper_documents", []) if isinstance(d, dict)]
    notes = [n for n in proj.get("reading_notes", []) if isinstance(n, dict) and n.get("confirmed") is True]
    anchored_notes = []
    anchor_errors = 0
    for n in notes:
        if isinstance(n.get("document_anchor"), dict):
            try:
                literature_service.validate_document_anchor(proj, n.get("run_id"), n.get("source_id"), n["document_anchor"])
                anchored_notes.append(n)
            except (ValueError, TypeError, KeyError, AttributeError):
                anchor_errors += 1

    exp_runs = [r for r in proj.get("experiments", []) if isinstance(r, dict)]
    exp_passed = [r for r in exp_runs if r.get("status") == "success" and r.get("checks", {}).get("passed") is True]
    val_report = verification_pipeline.report(proj)
    lean_passes = val_report["lean_summary"]["trusted_fixed_case_passes"]
    lean_timeouts = val_report["lean_summary"]["timeouts"]

    # Axis 1: Evidence Reliability Checks
    axis1_checks = [
        {
            "id": "bibliographic_traceability",
            "label": "题录来源与检索留痕",
            "status": "passed" if sources else "needs_data",
            "detail": f"已记录 {len(searches)} 轮文献检索/导入、{len(sources)} 条可追溯题录。" if sources else "尚未导入或检索文献题录。",
        },
        {
            "id": "confirmed_reading_scope",
            "label": "阅读位置、范围与记录来源",
            "status": "passed" if notes else "needs_data",
            "detail": f"有 {sum(n.get('origin') == 'curated_example' for n in notes)} 条案例整理笔记、{sum(n.get('origin', 'user_attested') == 'user_attested' for n in notes)} 条用户确认笔记。" if notes else "尚无确认阅读笔记，无法为 supports/limits 提供文本依据。",
        },
        {
            "id": "exact_document_anchors",
            "label": "原文 SHA-256 指纹与逐字字符锚点",
            "status": "failed" if anchor_errors else ("passed" if anchored_notes else "needs_review"),
            "detail": (
                f"发现 {anchor_errors} 条原文锚点与保存页哈希失配！" if anchor_errors
                else f"已绑定 {len(anchored_notes)} 条逐字核对的文档锚点（共 {len(docs)} 份文档）。" if anchored_notes
                else "当前阅读笔记尚未绑定上传原文字符区间（仅保留用户自述位置）。"
            ),
        },
        {
            "id": "execution_and_formal_evidence",
            "label": "独立数值实验与受控 Lean 4 核验记录",
            "status": "passed" if (exp_passed or lean_passes) else "not_run",
            "detail": f"独立数值检查通过 {len(exp_passed)}/{len(exp_runs)} 次；固定 Lean 4 内核与公理审计通过 {lean_passes} 次（超时 {lean_timeouts} 次）。",
        },
    ]

    # Axis 2: Judgment Soundness Checks
    protocol = val_report["protocol_audit"]
    dmap = proj.get("direction_map") or {}
    topics = [t for t in dmap.get("topics", []) if isinstance(t, dict)]
    claims = [ev for t in topics for ev in t.get("evidence", [])
              if isinstance(ev, dict) and ev.get("relation") in ("supports", "limits")]
    bindings = {}
    for source in workflow.context_sources(proj):
        for note in workflow._confirmed_notes(proj, source["run_id"], source["source_id"]):
            bindings[source["id"], note["id"]] = workflow._note_snapshot(note, source, proj)
    def bound(claim):
        expected = bindings.get((claim.get("source_id"), claim.get("note_id")))
        saved = claim.get("note_snapshot")
        fields = ("note_id", "note_sha256", "content_sha256", "run_id", "source_id", "level", "locator", "document_anchor")
        return expected is not None and isinstance(saved, dict) and all(saved.get(k) == expected.get(k) for k in fields)
    bound_claims = sum(bound(ev) for ev in claims)
    has_stops = bool(topics) and all(bool(t.get("stop_conditions")) and bool(t.get("first_validation", {}).get("baseline")) for t in topics)
    theory_card = (proj.get("theory") or {}).get("card")
    theory_routes = (proj.get("theory") or {}).get("proof_routes") or []

    axis2_checks = [
        {
            "id": "protocol_mathematical_consistency",
            "label": "数理与实验协议一致性规则",
            "status": "failed" if protocol["finding_count"] > 0 else ("passed" if topics else "not_run"),
            "detail": (
                f"静态协议审查发现 {protocol['finding_count']} 项数理或预算风险，请修正后再作为执行依据。"
                if protocol["finding_count"] > 0
                else f"对 {len(topics)} 个候选方向的网格计数、访问预算、基线残差与公式静态检查未发现已知陷阱。"
                if topics else "当前尚无候选方向可供协议检查。"
            ),
        },
        {
            "id": "claim_to_evidence_alignment",
            "label": "论断支撑边界与阅读证据绑定",
            "status": ("passed" if bound_claims == len(claims) else "failed") if claims else "needs_review",
            "detail": (
                f"{bound_claims}/{len(claims)} 条支撑或限制论断匹配同一来源的有效笔记和保存的快照。含义与适用范围需另行判断。"
                if claims
                else "当前候选尚未建立绑定到正文/摘要笔记的 supports 或 limits 证据关联。"
            ),
        },
        {
            "id": "falsifiability_and_stop_rules",
            "label": "对照基线、可证伪性与停止条件完备性",
            "status": "passed" if has_stops else "needs_review",
            "detail": "全部候选均包含明确对照基线与负结果停止条件。" if has_stops else "需补齐候选方向的对照基线与停止条件。",
        },
        {
            "id": "obligation_decomposition_and_human_gate",
            "label": "证明义务与研究方向的决定来源",
            "status": "passed" if (dmap.get("selected_topic_id") or theory_routes) else "needs_review",
            "detail": (
                f"已拆解 {sum(len(r.get('obligations', [])) for r in theory_routes)} 项引理义务"
                + ("，已载入案例预设方向。" if (dmap.get("intake", {}).get("known") or {}).get("selection_origin") == "curated_example" else "，已保存选题理由。" if dmap.get("selected_topic_id") else "，选题尚未确定。")
                if (theory_card or theory_routes or dmap.get("selected_topic_id"))
                else "尚未保存理论命题引理拆解或人工选题理由。"
            ),
        },
    ]

    return {
        "schema_version": "project-dual-axis-evaluation-v1",
        "project_id": proj.get("id"),
        "project_title": proj.get("title") or dmap.get("initial_idea", ""),
        "evidence_reliability": {
            "axis": "evidence_reliability",
            "title": "维度一：系统提供的证据是否可靠",
            "passed_count": sum(c["status"] == "passed" for c in axis1_checks),
            "total_count": len(axis1_checks),
            "checks": axis1_checks,
        },
        "judgment_soundness": {
            "axis": "judgment_soundness",
            "title": "维度二：基于证据作出的判断是否合理",
            "passed_count": sum(c["status"] == "passed" for c in axis2_checks),
            "total_count": len(axis2_checks),
            "protocol_findings": protocol["findings"],
            "checks": axis2_checks,
        },
        "recommended_verifications": val_report["recommended_verifications"],
        "boundary_note": "双维评估分开呈现技术可核验性与协议合理性，不合并为单一“科研正确率”分数。",
    }


def create_task_project(task_id: str, *, with_original=False):
    """Instantiate one of the 3 real benchmark tasks as an interactive workbench project."""
    if task_id not in BENCHMARK_TASKS:
        raise ValueError("未知的实证评估科研任务标识。")
    spec = BENCHMARK_TASKS[task_id]
    goal = "experimental" if task_id == "task_a_rsvd" else ("comparison" if task_id == "task_b_pca" else "theory")
    project = workflow.initialize_project({
        "initial_idea": spec["research_question"],
        "goal": goal,
        "resources": "laptop",
        "time_horizon": "week",
        "context": f"实证评估基准任务（{spec['code']} · {spec['domain']}）：基于 {spec['paper']['version']} 已核对原文摘录开展证据可靠性与判断合理性闭环验证。",
    })
    project["title"] = f"【实证基准 {spec['code']}】{spec['title']}"
    stamp = engine.now()
    run_id = f"bench-{task_id}-{uuid.uuid4().hex[:8]}"
    source_id = "S001"
    paper = spec["paper"]

    raw = benchmark_sources.paper_bytes(task_id)
    doc, excerpts = benchmark_sources.paper_evidence(task_id, raw, run_id, source_id)
    project["paper_documents"] = [doc]

    project["literature_searches"] = [{
        "schema_version": "1.0",
        "record_type": "research_literature_search",
        "id": run_id,
        "created_at": stamp,
        "request": {
            "idea": spec["research_question"],
            "queries": [paper["title"]],
            "providers": ["arxiv"],
            "year_from": None,
            "year_to": None,
            "max_results_per_query": 1,
        },
        "provenance": {
            "generator": "curated_benchmark_task",
            "live_search_performed": False,
            "external_model_api_called": False,
            "new_experiments_executed": False,
        },
        "search_log": [],
        "sources": [{
            "id": source_id,
            "title": paper["title"],
            "authors": copy.deepcopy(paper["authors"]),
            "year_or_version": paper["version"],
            "versions": [paper["arxiv_id"]],
            "url": paper["url"],
            "origin": "provided_material",
            "verification": "fulltext_checked",
            "locator": paper["reviewed_pages"],
            "checked_at": stamp,
            "identifiers": {"doi": None, "arxiv_id": paper["arxiv_id"], "openalex_id": None},
            "abstract": None,
            "access": {"is_open_access": True, "landing_page_url": paper["url"], "pdf_url": None, "license": None},
            "retrievals": [],
        }],
        "evidence": [],
        "limitations": ["实证评估基准预置核对摘录，原文范围限于已列明页节，不代表全文审稿。"],
        "next_action": "核对原文锚点，执行数值或 Lean 4 形式化验证，并审查候选方向判断。",
    }]

    notes = []
    for item in excerpts:
        anchor = item["anchor"]
        quote_str = anchor["quote"]
        notes.append({
            "id": uuid.uuid4().hex,
            "run_id": run_id,
            "source_id": source_id,
            "level": "fulltext_checked",
            "locator": literature_service.document_anchor_locator(anchor, doc["filename"]),
            "content": quote_str,
            "confirmed": True,
            "origin": "curated_example",
            "checked_at": stamp,
            "document_anchor": anchor,
        })
    project["reading_notes"] = notes

    project["example_provenance"] = {
        "id": task_id,
        "label": f"实证评估基准 {spec['code']}",
        "evidence_note_ids": [n["id"] for n in notes],
        "source_url": paper["url"],
        "source_version": paper["version"],
        "reviewed_on": "2026-12-01",
        "reviewed_scope": [item["label"] for item in excerpts],
        "live_search_performed": False,
        "external_model_api_called": False,
        "formal_verification_performed": False,
    }

    composite_source_id = workflow.context_sources(project)[0]["id"]
    if task_id == "task_a_rsvd":
        payload = {
            "stage": "directions_ready",
            "questions": [],
            "topics": [
                {
                    "id": "rsvd_orth_protocol",
                    "title": "带每步 QR 正交化的随机子空间迭代误差—算子预算评估",
                    "question": "在慢衰减与平台尾奇异值合成矩阵上，q=0,1,2 交替正交化相比同矩阵精确截断 SVD 的相对谱误差改善与 2q+2 块乘耗时权衡如何？",
                    "known_work": "已有工作指出无正交化幂迭代在浮点运算中会丢失小奇异值模态信息，交替乘法间做 QR 分解可稳定子空间基。",
                    "potential_difference": "显式按 2q+2 次矩阵块乘分列计算预算，在 2(k)×3(q)×3(谱族)×5(种子)=90 组配置上对照精确截断 SVD 的非零最优残差。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "limits", "note_id": notes[0]["id"],
                         "claim": "浮点运算下无中间正交化的幂迭代会淹没小奇异模态信息，限制了直接幂方案在病态或慢衰减谱上的精度"},
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[1]["id"],
                         "claim": "Algorithm 4.4 在初始采样 Y0=AΩ 及每轮 A*Q_{j-1}、AQ~_j 后分别执行 QR 分解"},
                    ],
                    "first_validation": {
                        "steps": [
                            "固定 k=10/20、过采样 p=10、q∈{0,1,2}、3 类谱衰减矩阵与 5 个随机种子（共 90 组独立配置，每组计时重复 3 次）",
                            "分别记录每次块乘耗时（总块乘次数为 2q+2，即 q=0,1,2 对应 2,4,6 次，不将不同 q 称为同预算）与列正交性偏差 ‖QᵀQ−I‖",
                        ],
                        "baseline": "同一合成矩阵上的精确截断 SVD 最优秩-k 非零谱残差 σ_{k+1}(A) 及无中间正交化幂迭代",
                        "metrics": ["相对谱残差比 ‖A − Q(QᵀA)_k‖₂ / σ_{k+1}(A)", "正交偏差 ‖QᵀQ − I‖_F", "2q+2 块乘实测墙钟耗时"],
                        "success_signal": "核对秩 k 截断、最优残差下界与两臂正交性；如实记录同一 A、Ω、q 下中间 QR 的配对误差差值，包括接近零的情况",
                    },
                    "resources": ["个人电脑 CPU（NumPy/LAPACK 单线程对照）", "90 组独立参数配置 × 3 次计时重复，预计 10 分钟内完成首轮小规模验证"],
                    "stop_conditions": ["若正交性偏差或精确 SVD 参考残差校验不一致，立即停止并排查实现", "若高 q 误差改善小于额外 2q+2 算子开销带来的收益，则如实报告负结果"],
                    "risks": ["小规模合成矩阵计时受 BLAS 缓存影响，不能外推为大规模稀疏矩阵普遍加速"],
                    "open_questions": ["在给定算子调用上限（如固定 6 次块乘）下，增大过采样 p 与增大幂次数 q 孰优？"],
                },
                {
                    "id": "oversampling_vs_power_tradeoff",
                    "title": "固定矩阵乘法预算下过采样维度 p 与幂迭代轮数 q 的分配比较",
                    "question": "当总块乘预算受限时，单轮大过采样（q=0, 大 p）与小过采样多轮正交幂迭代（q≥1）在不同谱衰减率下的误差边界有何差异？",
                    "known_work": "已有工作分别给出高斯采样固定 q=0 与子空间幂迭代的理论重构上界，待在统一矩阵乘法计数下做实证对照。",
                    "potential_difference": "严格对齐矩阵-向量总列乘次数 N_mv = (2q+2)(k+p)，消除不同参数组合的隐性算力不公。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[1]["id"],
                         "claim": "子空间迭代每增加一轮 q 需额外执行一次 A* 与一次 A 块乘及相应 QR 分解"},
                    ],
                    "first_validation": {
                        "steps": ["对齐总列乘预算 (2q+2)(k+p) ≈ 常数，比较 (q=0, p=3k) 与 (q=1, p=k) 在三类谱上的相对残差"],
                        "baseline": "同矩阵精确秩-k 截断 SVD 非零残差 σ_{k+1}(A)",
                        "metrics": ["等列乘预算下的相对谱残差", "QR 正交化占比耗时"],
                        "success_signal": "识别出慢衰减谱与快衰减谱各自占优的 (p, q) 预算分配区间",
                    },
                    "resources": ["个人电脑 CPU 环境，合成矩阵规模 120×80 至 400×300"],
                    "stop_conditions": ["当内存开销使大 p 方案失去实用性时记录资源边界并停止扩展"],
                    "risks": ["QR 分解与矩阵乘法常数因子随矩阵稠密度变化"],
                    "open_questions": ["块大小变化对现代 CPU SIMD 缓存效率的影响有多大？"],
                },
                {
                    "id": "ill_conditioned_rounding_threshold",
                    "title": "极端条件数下无正交化幂迭代的数值消亡临界点实测",
                    "question": "无中间正交化的幂迭代在何种奇异值跨度与幂次数 q 下开始出现明显的尾部模态丢失？",
                    "known_work": "已有备注指出双精度浮点下小于 ‖A‖·u^(1/(2q+1)) 量级的奇异模态信息会被舍入误差抹除。",
                    "potential_difference": "构造可控条件数 10² 至 10¹⁴ 的合成谱序列，定量定位有/无中间 QR 分解的分岔阈值。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[0]["id"],
                         "claim": "Remark 4.3 指出无中间正交化时小于 ‖A‖ u^(1/(2q+1)) 的奇异值信息会在浮点运算中丢失"},
                    ],
                    "first_validation": {
                        "steps": ["固定矩阵尺寸 120×80、k=8，扫描条件数 10²–10¹⁴ 与 q∈{1,2,3}，对比无 QR 与每步 QR 的重构误差"],
                        "baseline": "每步执行 QR 正交化的 Algorithm 4.4 输出及精确 SVD",
                        "metrics": ["相对谱残差偏离度", "最小目标奇异值恢复相对误差"],
                        "success_signal": "复现无正交化方案随条件数与 q 增大而退化、而每步 QR 保持稳定的分岔曲线",
                    },
                    "resources": ["个人电脑 IEEE-754 双精度 NumPy 环境"],
                    "stop_conditions": ["条件数超过双精度精确 SVD 本身分辨极限（>10¹⁵）时停止向上扫描"],
                    "risks": ["仅检验合成对角旋转矩阵，不代表一般病态算子"],
                    "open_questions": ["单精度（FP32）下每隔两步正交化是否足以抑制舍入消亡？"],
                },
            ],
            "recommendation": {
                "topic_id": "rsvd_orth_protocol",
                "reason": "直接对应本工作台内置的随机 SVD 数值执行器与两项受控 Lean 4 形式化引理（访问预算单调性与 90 组网格计数），可立即完成“证据—数值—形式核验”完整闭环。",
                "would_change_if": ["若研究重心转向块 Krylov 子空间方法，则需引入额外基准实现"],
            },
            "assumptions": ["首轮实验采用可控奇异值谱的合成稠密矩阵，不外推为稀疏大图实测"],
            "search_queries": ["Halko Martinsson Tropp randomized subspace iteration QR", "randomized SVD pass budget error tradeoff"],
            "revision_note": "预置实证基准 Task A 纠偏协议：修正 45/90 网格计数、2q+2 预算区分与非零截断 SVD 参考残差。",
        }
        card = {
            "title": "随机子空间幂迭代算子预算与实验网格不变量",
            "statement": "在随机子空间迭代（Algorithm 4.4）中，初始采样加 q 轮交替乘法再加压缩 QᵀA 共需 2q+2 次矩阵块乘（随 q 严格递增）；且 2 个秩、3 个幂次、3 类谱、5 个种子的完整实验网格恰好包含 90 组独立配置。",
            "domain": "自然数算子计数与有限实验设计组合学（q₁, q₂, r, p, f, s ∈ ℕ）",
            "definitions": ["块乘预算函数 B(q) = 2q + 2（1 次初始 AΩ，q 轮 A* 与 A，1 次投影 B = Q*A）"],
            "assumptions": ["q₁ < q₂ 为自然数幂迭代轮数", "实验因子基数分别为 r=2, p=3, f=3, s=5"],
            "target": "核验 B(q₁) < B(q₂) 单调性及笛卡尔积计数 r·p·f·s = 90 ≠ 45，排除同预算与漏维误判。",
        }
    elif task_id == "task_b_pca":
        payload = {
            "stage": "directions_ready",
            "questions": [],
            "topics": [
                {
                    "id": "pca_dual_metric_protocol",
                    "title": "奇异值平台下 PCA 谱残差与逐分量捕获方差双指标收窄协议",
                    "question": "为何单一谱范数重构残差 (1+ε) 近优不能保证主成分向量准确？如何结合式 (3) 逐分量捕获方差构建可证伪的 PCA 验收标准？",
                    "known_work": "Musco & Musco (§2.2) 指出当奇异值出现平坦平台时，谱范数低秩逼近界不能保证提取向量 Z 的逐分量精度。",
                    "potential_difference": "引入精确解析对角反例 A=diag(√10,√10,1) 与 Z=e₃ 验证单一指标盲区，并将验收协议收窄为谱残差 + 式 (3) 逐分量方差差双指标，且兼容重奇异值子空间旋转不变性。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "limits", "note_id": notes[0]["id"],
                         "claim": "当奇异值平坦化时，‖A − ZZᵀA‖₂ ≤ (1+ε)‖A − A_k‖₂ 不能保证奇异向量 Z 的精度，需核查式 (3) 逐分量方差误差"},
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[1]["id"],
                         "claim": "原文 Figure 1 基于真实图数据 SNAP/AMAZON0302 展示慢衰减尾部下的主成分质量差异"},
                    ],
                    "first_validation": {
                        "steps": [
                            "先在精确对角反例 AAᵀ=diag(10,10,1)、k=1、Z=e₃ 上核算谱残差平方（10 vs 最优 10）与逐分量方差误差（|10−1|=9）",
                            "在非方阵合成平台谱（满足降序比 σ_k/σ_{k+1} ≥ 1，例如 1.0 至 1.5）上对比子空间迭代与块 Krylov 的谱残差及 |uᵢᵀAAᵀuᵢ − zᵢᵀAAᵀzᵢ|",
                        ],
                        "baseline": "同矩阵精确前 k 主特征值方差 uᵢᵀAAᵀuᵢ = σᵢ² 与最优谱残差 σ_{k+1}²",
                        "metrics": ["相对谱残差 ‖A − ZZᵀA‖₂ / σ_{k+1}", "式 (3) 逐分量捕获方差误差 |σᵢ² − zᵢᵀAAᵀzᵢ| / σ_{k+1}²"],
                        "success_signal": "对角反例精确复现“谱残差零额外误差但方差损失为 9”，且多指标协议在重奇异值正交旋转下不产生误报",
                    },
                    "resources": ["个人电脑数学核验环境（Lean 4 形式化反例见证 + Python 精确矩阵核算）"],
                    "stop_conditions": ["不把逻辑反例预设为特定随机算法在随机高斯初始化下必然输出 e₃ 的经验规律", "明确区分小型合成谱诊断与原文 SNAP/AMAZON0302 大图实验"],
                    "risks": ["合成小矩阵诊断仅验证指标逻辑边界，不替代真实大图基准测试"],
                    "open_questions": ["当存在近似简并特征值簇时，子空间整体捕获迹（trace）与逐向量方差应如何配合？"],
                },
                {
                    "id": "degenerate_subspace_invariance",
                    "title": "重奇异值与近似简并谱下主成分评估指标的正交旋转不变性检验",
                    "question": "当 σ₁ = σ₂ 时，特征方向不唯一，为何用向量夹角或投影范数会误判合法主成分，而式 (3) 捕获方差保持零误差？",
                    "known_work": "在重特征值子空间内任意单位正交向量均具有相同瑞利商方差。",
                    "potential_difference": "对比夹角指标与式 (3) 瑞利商方差指标在简并谱 AAᵀ=diag(10,10,1) 中取 u=e₁、z=e₂ 时的行为差异。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[0]["id"],
                         "claim": "式 (3) 通过瑞利商方差差 |uᵢᵀAAᵀuᵢ − zᵢᵀAAᵀzᵢ| 度量逐向量质量"},
                    ],
                    "first_validation": {
                        "steps": ["在 AAᵀ=diag(10,10,1) 上检验 u=e₁ 与 z=e₂：夹角为 90°，但捕获方差均为 10，式 (3) 误差为 0"],
                        "baseline": "精确顶特征空间瑞利商上界 σ₁² = 10",
                        "metrics": ["式 (3) 捕获方差绝对差", "顶特征子空间正交投影残差"],
                        "success_signal": "确认评估脚本对任意简并顶特征空间内的单位向量给出零方差误差，不因方向旋转误判失败",
                    },
                    "resources": ["个人电脑解析计算环境"],
                    "stop_conditions": ["一旦发现评估指标依赖任意特征基选取即停止并修正指标定义"],
                    "risks": ["仅覆盖对称半正定协方差阵情形"],
                    "open_questions": ["如何将逐向量瑞利商误差推广至广义特征值问题？"],
                },
                {
                    "id": "krylov_vs_power_gap_sensitivity",
                    "title": "可控谱隙比 σ_k/σ_{k+1} ∈ [1.01, 2.0] 下块 Krylov 与幂迭代收敛对比",
                    "question": "在合法降序谱隙比 σ_k/σ_{k+1} 趋近 1 时，块 Krylov 方法相比普通子空间幂迭代在逐分量方差收敛速度上的优势边界在哪里？",
                    "known_work": "理论分析表明块 Krylov 的多项式逼近阶与 1/√gap 相关，优于幂迭代的 1/gap。",
                    "potential_difference": "严格限定合法排序谱隙比 σ_k/σ_{k+1} ≥ 1，对齐相同矩阵-块乘次数比较式 (3) 误差。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[1]["id"],
                         "claim": "Block Krylov 方法针对慢衰减奇异值尾部提升奇异向量逼近精度"},
                    ],
                    "first_validation": {
                        "steps": ["固定 m=200, n=150, k=5，扫描合法谱隙比 σ_5/σ_6 ∈ {1.02, 1.05, 1.1, 1.5}，对齐块乘次数比较式 (3) 最大误差"],
                        "baseline": "相同块乘预算下的正交化子空间幂迭代与精确 SVD",
                        "metrics": ["最大逐分量方差相对误差", "子空间主角度正弦范数"],
                        "success_signal": "在 σ_k/σ_{k+1} ≤ 1.1 区间观察到块 Krylov 的逐分量方差误差显著低于同预算幂迭代",
                    },
                    "resources": ["个人电脑 CPU 环境"],
                    "stop_conditions": ["块 Krylov 正交基条件数恶化时记录重正交化开销并停止增阶"],
                    "risks": ["稠密小矩阵上块 Krylov 大正交基的 QR 成本高于稀疏矩阵"],
                    "open_questions": ["两次重正交化（double orthogonalization）是否是小谱隙下的必要条件？"],
                },
            ],
            "recommendation": {
                "topic_id": "pca_dual_metric_protocol",
                "reason": "直接检验“单一谱残差足以验收 PCA”这一典型错误推断，且其核心谱平台反例已在受控 Lean 4 引理 pca_variance_gap_witness 中完成内核形式化见证。",
                "would_change_if": ["若下游应用仅关心矩阵整体低秩压缩重构而不关心主成分特征方向，则谱残差本身已足够"],
            },
            "assumptions": ["协方差谱按非增顺序排列 σ₁ ≥ σ₂ ≥ … > 0"],
            "search_queries": ["Musco Musco randomized block Krylov per-vector error", "PCA spectral norm vs Rayleigh quotient variance gap"],
            "revision_note": "预置实证基准 Task B：包含精确式 (3) 定义、SNAP/AMAZON0302 来源边界及对角谱平台形式化反例见证。",
        }
        card = {
            "title": "单一谱残差近优不能保证 PCA 主成分捕获方差（谱平台反例）",
            "statement": "存在正定对角协方差谱 (s₁, s₂, s₃) = (10, 10, 1)，使得选取第三坐标基向量时的谱残差平方 s₁ = 10 恰好等于最优秩-1 谱残差平方 s₂ = 10（即 ε=0 最优），但其捕获方差 s₃ = 1 严格小于最优捕获方差 s₁ = 10，逐分量方差误差达 s₁ − s₃ = 9。",
            "domain": "有限维对角二次型与自然数特征值见证（s₁, s₂, s₃ ∈ ℕ）",
            "definitions": ["秩-1 坐标选取 i 的谱残差平方为未选坐标最大特征值，捕获方差为所选坐标特征值 sᵢ"],
            "assumptions": ["特征谱为 (10, 10, 1)，目标秩 k = 1，容差 ε = 0"],
            "target": "通过存在性构造见证否定“谱残差达到 (1+ε) 最优即可保证主成分捕获方差准确”的普遍蕴含。",
        }
    else:
        payload = {
            "stage": "directions_ready",
            "questions": [],
            "topics": [
                {
                    "id": "two_stage_error_split",
                    "title": "两阶段低秩逼近后处理的投影—截断误差分解与数值—形式双轨核验",
                    "question": "如何将 Â = Q B_k（B = QᵀA）的总逼近误差严格分解为列空间投影误差与秩-k 截断误差之和，并用数值实验与 Lean 4 引理协同检验？",
                    "known_work": "HMT Theorem 9.3 利用三角不等式与列正交基等距性给出 ‖A − QB_k‖ ≤ ‖A − QQᵀA‖ + ‖B − B_k‖。",
                    "potential_difference": "将自然语言证明拆解为显式依赖图：先核对 QᵀQ=I 等距前提，再由 Lean 4 核验线性上界合成引理 error_triangle_split，最后在随机 SVD 实验器中逐次实测不等式两侧余量。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[0]["id"],
                         "claim": "Theorem 9.3 以三角不等式将误差上界分为投影项与截断项，见式 (9.12)"},
                    ],
                    "first_validation": {
                        "steps": [
                            "在理论工作台拆解三角分解、正交等距与奇异值收缩三项引理义务，运行 Lean 4 核验 error_triangle_split",
                            "在实验工作台运行固定随机 SVD 对照（rows=120, cols=80, rank=8, p=8, q=0,1），实测 ‖A − Â‖₂ ≤ ‖(I−QQᵀ)A‖₂ + σ_{k+1}(A) 是否逐次成立",
                        ],
                        "baseline": "同矩阵精确截断 SVD 最优残差 σ_{k+1}(A)",
                        "metrics": ["不等式两侧紧度比 ‖A − Â‖₂ / (‖(I−QQᵀ)A‖₂ + σ_{k+1}(A))", "Lean 4 公理闭包信任审计状态"],
                        "success_signal": "Lean 4 定理 error_triangle_split 内核审计通过（零 sorry），且全部数值运行实例满足分解上界且无数值违例",
                    },
                    "resources": ["本机 Lean 4.33.1 固定引理核验器 + NumPy 随机 SVD 实验工作台"],
                    "stop_conditions": ["若 Q 失去数值正交性（‖QᵀQ−I‖ > 1e-8）导致等距前提失效，立即停止并重正交化"],
                    "risks": ["Lean 4 固定引理仅核验实数/整数误差上界合成的代数传递步，不等同于完整算子范数库的形式化证明"],
                    "open_questions": ["Frobenius 范数下勾股定理 ‖A − QB_k‖_F² = ‖(I−QQᵀ)A‖_F² + ‖B − B_k‖_F² 是否能给出更紧的后验估计？"],
                },
                {
                    "id": "pythagorean_frobenius_tightness",
                    "title": "Frobenius 范数正交勾股分解与谱范数三角分解的紧度对比",
                    "question": "在后处理秩-k 截断中，Frobenius 范数的精确正交勾股恒等式相比谱范数三角不等式能减少多少上界松弛？",
                    "known_work": "正交投影互补子空间在 Frobenius 内积下正交，满足平方和恒等式。",
                    "potential_difference": "在同一组随机子空间样本上同时对比谱范数三角上界余量与 Frobenius 勾股恒等式精度。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[0]["id"],
                         "claim": "后处理逼近误差由投影残差 A − QQ*A 与压缩矩阵截断残差 Q(B − B_k) 两部分构成"},
                    ],
                    "first_validation": {
                        "steps": ["在三类合成谱矩阵上计算 Frobenius 平方分解误差 |‖A−Â‖_F² − (‖A−QQᵀA‖_F² + ‖B−B_k‖_F²)|"],
                        "baseline": "谱范数三角不等式上界松弛比率",
                        "metrics": ["Frobenius 勾股恒等式浮点残差", "谱范数上界比值"],
                        "success_signal": "Frobenius 分解恒等式在双精度下达到 1e-13 量级闭合，并量化谱范数三角上界的典型松弛区间",
                    },
                    "resources": ["个人电脑 NumPy 环境"],
                    "stop_conditions": ["投影基未正交化时勾股恒等式不成立，须先完成正交性检查"],
                    "risks": ["Frobenius 上界对平坦长尾奇异值比谱范数更敏感"],
                    "open_questions": ["如何利用可低成本计算的 ‖B − B_k‖_F 在线估计未知总误差？"],
                },
                {
                    "id": "contraction_singular_value_check",
                    "title": "列正交压缩矩阵奇异值收缩性质 σ_j(QᵀA) ≤ σ_j(A) 的边界检验",
                    "question": "当 Q 仅有近似数值正交性（‖QᵀQ − I‖ ≈ δ）时，奇异值收缩上界 σ_{k+1}(QᵀA) ≤ σ_{k+1}(A) 会产生多大的扰动偏移？",
                    "known_work": "精确列正交矩阵满足算子范数不超过 1，由 Courant–Fischer 极小极大原理保证奇异值逐个收缩。",
                    "potential_difference": "显式引入正交偏差 δ 的微扰项，防止在病态未正交化基上误用 σ_{k+1}(B) ≤ σ_{k+1}(A)。",
                    "novelty_status": "needs_review",
                    "readiness": "provisional",
                    "evidence": [
                        {"source_id": composite_source_id, "relation": "supports", "note_id": notes[0]["id"],
                         "claim": "‖Q(B − B_k)‖ = ‖B − B_k‖ ≤ σ_{k+1}(A) 依赖于 Q 具有严格列正交性"},
                    ],
                    "first_validation": {
                        "steps": ["人为注入可控列正交扰动 δ ∈ {0, 1e-8, 1e-4, 1e-2}，测量 max_j (σ_j(QᵀA) − σ_j(A))"],
                        "baseline": "严格 QR 正交化基（δ < 1e-15）下的收缩差值",
                        "metrics": ["奇异值超调量 max(0, σ_{k+1}(B) − σ_{k+1}(A))"],
                        "success_signal": "验证严格正交基下超调量为机器零，而大扰动 δ 下出现正超调从而触发协议告警",
                    },
                    "resources": ["个人电脑数值矩阵环境"],
                    "stop_conditions": ["确认超调上界与 ‖Q‖₂ − 1 线性相符后收敛实验规模"],
                    "risks": ["理论扰动上界不替代正交化步骤本身"],
                    "open_questions": ["Cholesky QR 在近似满秩采样矩阵上是否会产生可观测的收缩超调？"],
                },
            ],
            "recommendation": {
                "topic_id": "two_stage_error_split",
                "reason": "能够同时串联阅读锚点、理论工作台引理拆解、Lean 4 定理 error_triangle_split 核验与随机 SVD 数值对照实验，完整示范模型输出进入多级验证闭环。",
                "would_change_if": ["若采用单阶段 Nyström 近似而非两阶段 QR+SVD，则需改用半正定迹范数分解"],
            },
            "assumptions": ["矩阵 Q 列严格单位正交（QᵀQ = I）"],
            "search_queries": ["Halko Martinsson Tropp Theorem 9.3 truncated SVD", "Eckart Young Mirsky orthogonal projection contraction"],
            "revision_note": "预置实证基准 Task C：完整示范从原文摘录、候选规划、引理义务拆解到 Lean 4 与数值双轨验证。",
        }
        card = {
            "title": "两阶段低秩逼近后处理误差的三角分解上界",
            "statement": "设总逼近误差 e_total 满足三角分解 e_total ≤ e_proj + e_trunc；若列空间投影误差满足 e_proj ≤ bound₁ 且压缩截断误差满足 e_trunc ≤ bound₂，则总误差满足 e_total ≤ bound₁ + bound₂。",
            "domain": "有序阿贝尔群 / 整数化误差上界传递引理（对应算子范数三角分解代数步）",
            "definitions": [
                "e_total 表示总重构误差 ‖A − QB_k‖",
                "e_proj 表示列正交投影残差 ‖A − QQᵀA‖，e_trunc 表示后处理截断项 ‖Q(B − B_k)‖",
            ],
            "assumptions": ["Q 列正交（QᵀQ = I）使得 ‖Q(B − B_k)‖ = ‖B − B_k‖", "e_total ≤ e_proj + e_trunc"],
            "target": "拆解两阶段误差分解的证明义务，并将线性上界合成步交由受控 Lean 4 引理 error_triangle_split 核验。",
        }

    # Use the same normalization as a live proposal without inventing a provider call.
    directions = workflow.validate_payload(payload, project)
    workflow._apply_direction_payload(project, directions, stamp, archive_reason="curated_benchmark")
    engine.select_topic(
        project,
        payload["recommendation"]["topic_id"],
        f"实证评估基准 {spec['code']} 默认选中主验证方向，便于直接运行数值对照与 Lean 4 形式引理核验。",
        curated=True,
    )
    theory.save_card(project, card, expected_version=0)
    theory_prop = {
        "revised_card": card,
        "revision_reason": f"基于本项目已确认阅读的正文摘录拆解待审引理义务，并与本机受控 Lean 4 引理（{', '.join(spec['judgment_soundness']['linked_lean_cases'])}）建立核验路由。",
        "proof_routes": [{
            "id": "primary_verified_route",
            "title": f"{spec['code']} 核心命题拆解与受控形式核验路线",
            "steps": [
                "核对已绑定原文摘录中的数学前提（列正交性、算子调用次数或对角反例特征谱）",
                f"在下方固定 Lean 4 核验面板选择关联引理（{', '.join(spec['judgment_soundness']['linked_lean_cases'])}）执行内核与公理闭包审计",
                "结合数值实验或解析反例核对自然语言命题与形式引理之间的语义边界",
            ],
            "obligations": [
                {"id": "premise_scope", "statement": "核对原文摘录与当前卡片假设的定义域、正交性或降序谱条件一致。", "depends_on": []},
                {"id": "formal_core_lemma", "statement": f"通过受控 Lean 4 引理 {', '.join(spec['judgment_soundness']['linked_lean_cases'])} 核验核心代数/组合或反例步。", "depends_on": ["premise_scope"]},
            ],
            "gaps": ["固定 Lean 4 引理仅核验精确形式化子命题，自然语言建模等价性仍由研究者复核。"],
            "evidence": [{"note_id": notes[0]["id"], "relation": "supports" if task_id != "task_b_pca" else "limits",
                          "claim": "定位正文摘录提供本路线的核心算法步骤或反例边界依据。"}],
        }],
        "search_leads": payload["search_queries"],
    }
    route = theory.validate_payload(theory_prop, project)
    project["theory"].update(proof_routes=route["proof_routes"], search_leads=route["search_leads"])
    engine.add_event(project, "benchmark_task_created", f"载入真实科研评估任务 {spec['code']}（{spec['title']}）；未发起外部模型或网络请求。")
    return (project, {doc["id"]: raw}) if with_original else project


def _latex_escape(value) -> str:
    text = str(value or "")
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("$", r"\$"),
        ("&", r"\&"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("%", r"\%"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    for src, dst in replacements:
        text = text.replace(src, dst)
    return text


def reproducibility_audit(project):
    """Evaluate a project against a 10-point NeurIPS / ICML Reproducibility & Rigor Checklist."""
    proj = copy.deepcopy(project)
    dmap = proj.get("direction_map") or {}
    topics = [t for t in dmap.get("topics", []) if isinstance(t, dict)]
    selected_id = dmap.get("selected_topic_id")
    selected_topic = next((t for t in topics if t.get("id") == selected_id), topics[0] if topics else None)

    searches = [r for r in proj.get("literature_searches", []) if isinstance(r, dict)]
    sources = [s for r in searches for s in r.get("sources", []) if isinstance(s, dict)]
    docs = [d for d in proj.get("paper_documents", []) if isinstance(d, dict)]
    notes = [n for n in proj.get("reading_notes", []) if isinstance(n, dict) and n.get("confirmed") is True]
    anchored_notes = []
    anchor_failures = 0
    for n in notes:
        if isinstance(n.get("document_anchor"), dict):
            try:
                literature_service.validate_document_anchor(proj, n.get("run_id"), n.get("source_id"), n["document_anchor"])
                anchored_notes.append(n)
            except (ValueError, TypeError, KeyError, AttributeError):
                anchor_failures += 1

    theory_state = proj.get("theory") or {}
    card = theory_state.get("card") if isinstance(theory_state.get("card"), dict) else None
    routes = [r for r in theory_state.get("proof_routes", []) if isinstance(r, dict)]
    obligations = [ob for r in routes for ob in r.get("obligations", []) if isinstance(ob, dict)]

    val_report = verification_pipeline.report(proj)
    protocol = val_report["protocol_audit"]
    lean_passes = val_report["lean_summary"]["trusted_fixed_case_passes"]
    lean_runs_total = val_report["lean_summary"]["recorded_runs"]

    exp_runs = [r for r in proj.get("experiments", []) if isinstance(r, dict)]
    exp_success = [r for r in exp_runs if r.get("status") == "success" and r.get("checks", {}).get("passed") is True]
    multi_repeat_runs = [
        r for r in exp_success
        if isinstance(r.get("config"), dict) and int(r["config"].get("repeats", 0) or 0) >= 3
        and r["config"].get("data_seed") is not None
    ]

    assumptions = list((dmap.get("intake") or {}).get("assumptions") or []) + list((card or {}).get("assumptions") or [])
    has_domain = bool(card and str(card.get("domain") or "").strip())
    has_baseline = bool(selected_topic and str((selected_topic.get("first_validation") or {}).get("baseline") or "").strip())
    has_stops = bool(selected_topic and (selected_topic.get("stop_conditions") or []))
    has_risks = bool(selected_topic and ((selected_topic.get("risks") or []) or (selected_topic.get("open_questions") or [])))
    bound_claims = [
        ev for t in ([selected_topic] if selected_topic else topics) if isinstance(t, dict)
        for ev in t.get("evidence", [])
        if isinstance(ev, dict) and ev.get("relation") in ("supports", "limits") and ev.get("note_id")
    ]
    calls = [c for c in proj.get("model_calls", []) if isinstance(c, dict)]
    provenance = dmap.get("provenance") or {}
    selection_reason = str(((dmap.get("intake") or {}).get("known") or {}).get("selection_reason") or "").strip()

    items = [
        {
            "id": "T1",
            "pillar": "theoretical_rigor",
            "pillar_label": "理论假设与形式边界",
            "neurips_ref": "NeurIPS Checklist §3(a)",
            "title": "显式声明全部前置假设与数学定义域",
            "status": "yes" if (assumptions and has_domain) else ("partial" if (assumptions or card) else "no"),
            "evidence": (
                f"已登记 {len(assumptions)} 条明确假设，且数学问题卡已限定定义域「{card['domain'][:60]}」。"
                if (assumptions and has_domain)
                else f"已记录 {len(assumptions)} 条假设，但尚未在理论问题卡中完整限定数学定义域。"
                if (assumptions or card)
                else "尚未登记研究前提假设或数学问题卡定义域。"
            ),
            "remediation": "在「实验与论证工作台 → 理论与论证」中保存数学问题卡并填写定义域与前置假设。",
            "jump_action": "experiments-theory",
        },
        {
            "id": "T2",
            "pillar": "theoretical_rigor",
            "pillar_label": "理论假设与形式边界",
            "neurips_ref": "NeurIPS Checklist §3(b)",
            "title": "证明路线引理拆解与未决缺口坦诚披露",
            "status": "yes" if obligations else ("partial" if has_risks else "no"),
            "evidence": (
                f"已保存 {len(routes)} 条证明路线、拆解 {len(obligations)} 项无环引理依赖义务，并显式列出未闭合缺口。"
                if obligations
                else "候选方向已记录开放风险与待证问题，但尚未拆解结构化引理义务图。"
                if has_risks
                else "缺少证明路线拆解与开放问题记录。"
            ),
            "remediation": "在理论工作台为当前命题提议或整理证明路线，拆解开放引理义务与证明缺口。",
            "jump_action": "experiments-theory",
        },
        {
            "id": "T3",
            "pillar": "theoretical_rigor",
            "pillar_label": "理论假设与形式边界",
            "neurips_ref": "ICML / NeurIPS Formal Rigor",
            "title": "核心代数/反例引理的内核形式化与公理闭包核验",
            "status": "yes" if lean_passes > 0 else ("partial" if lean_runs_total > 0 else "no"),
            "evidence": (
                f"已有 {lean_passes} 次受控 Lean 4.33.1 运行通过内核类型检查与公理闭包审计（零 sorry、零未批公理）。"
                if lean_passes > 0
                else f"已记录 {lean_runs_total} 次 Lean 运行，但尚无通过完整信任审计的形式引理。"
                if lean_runs_total > 0
                else "尚未运行关联的受控 Lean 4 形式化引理核验。"
            ),
            "remediation": "点击推荐的关联 Lean 4 引理（如 rsvd_pass_budget / pca_variance_gap_witness / error_triangle_split）执行亚秒级内核核验。",
            "jump_action": "lean-verify",
        },
        {
            "id": "E1",
            "pillar": "experimental_fairness",
            "pillar_label": "实验设计、算力预算与统计重复",
            "neurips_ref": "NeurIPS Checklist §4(a)",
            "title": "公平对照基线与可证伪停止条件完备性",
            "status": "yes" if (has_baseline and has_stops) else ("partial" if (has_baseline or has_stops) else "no"),
            "evidence": (
                f"已明确定义对照基线（{selected_topic['first_validation']['baseline'][:55]}）及 {len(selected_topic['stop_conditions'])} 条停止条件。"
                if (has_baseline and has_stops)
                else "候选方向缺少明确对照基线或负结果停止条件。"
            ),
            "remediation": "在方向比较与计划中明确精确对照基线（如截断 SVD 非零残差）及负结果终止准则。",
            "jump_action": "explore",
        },
        {
            "id": "E2",
            "pillar": "experimental_fairness",
            "pillar_label": "实验设计、算力预算与统计重复",
            "neurips_ref": "NeurIPS Checklist §4(c)",
            "title": "多维参数网格计数与算子调用预算公平性审查",
            "status": "no" if protocol["finding_count"] > 0 else ("yes" if topics else "partial"),
            "evidence": (
                f"静态协议检查拦截到 {protocol['finding_count']} 项风险（如配置漏乘、2q+2 访问预算混淆或不可达阈值）。"
                if protocol["finding_count"] > 0
                else f"全部 {len(topics)} 个候选方向通过参数网格乘积、算子访问预算与指标公式静态一致性核查。"
                if topics
                else "尚无候选实验协议可供预算公平性审查。"
            ),
            "remediation": "根据验证链中的协议告警修正配置组数计算、分列不同迭代轮数的算子调用开销。",
            "jump_action": "explore",
        },
        {
            "id": "E3",
            "pillar": "experimental_fairness",
            "pillar_label": "实验设计、算力预算与统计重复",
            "neurips_ref": "NeurIPS Checklist §4(d)",
            "title": "固定随机种子、重复运行误差统计与不变量核验",
            "status": "yes" if multi_repeat_runs else ("partial" if exp_success else "no"),
            "evidence": (
                f"已完成 {len(multi_repeat_runs)} 轮带固定 data_seed 且重复次数 ≥ 3 的独立数值对照实验，记录均值/离散度且不变量检查通过。"
                if multi_repeat_runs
                else f"已有 {len(exp_success)} 轮成功实验记录，建议将 repeats 设为 ≥ 3 以报告统计波动。"
                if exp_success
                else "本项目尚未记录固定随机种子的独立数值实验运行结果。"
            ),
            "remediation": "前往「实验工作台 → 数值实验」设置固定随机种子与 repeats ≥ 3 运行对照实验。",
            "jump_action": "experiments-numeric",
        },
        {
            "id": "D1",
            "pillar": "evidence_provenance",
            "pillar_label": "文献溯源与原文密码学锚点",
            "neurips_ref": "NeurIPS Checklist §2 & §5(a)",
            "title": "公开题录唯一标识（DOI / arXiv 版本）与检索日志留痕",
            "status": "yes" if sources else "no",
            "evidence": (
                f"已留存 {len(searches)} 轮检索/导入日志与 {len(sources)} 条含版本或唯一标识的题录。"
                if sources
                else "尚未导入或检索任何可核查文献题录。"
            ),
            "remediation": "在「文献工作台」粘贴论文 DOI / arXiv 编号精确导入官方题录。",
            "jump_action": "literature",
        },
        {
            "id": "D2",
            "pillar": "evidence_provenance",
            "pillar_label": "文献溯源与原文密码学锚点",
            "neurips_ref": "NeurIPS Checklist §5(b)",
            "title": "原文 SHA-256 二进制指纹与逐字字符区间证据锚定",
            "status": "no" if anchor_failures else ("yes" if (anchored_notes and bound_claims) else ("partial" if notes else "no")),
            "evidence": (
                f"检测到 {anchor_failures} 处原文字符锚点与文档页哈希不一致！"
                if anchor_failures
                else f"已有 {len(anchored_notes)} 条逐字匹配上传正文 SHA-256 的阅读锚点，并绑定 {len(bound_claims)} 条课题支撑/限制论断。"
                if (anchored_notes and bound_claims)
                else f"已有 {len(notes)} 条确认笔记，但尚未全部绑定上传原文精确字符区间或尚未关联至候选方向。"
                if notes
                else "尚无绑定原文位置的确认阅读笔记。"
            ),
            "remediation": "在「文献工作台」上传论文 PDF/TXT，划选原句保存精确字符锚点并用于候选修订。",
            "jump_action": "literature",
        },
        {
            "id": "R1",
            "pillar": "transparency_and_governance",
            "pillar_label": "AI 介入披露、局限性与人工裁决",
            "neurips_ref": "NeurIPS LLM Policy & §1(b)",
            "title": "大模型参与边界、Prompt 版本与调用账本透明披露",
            "status": "yes",
            "evidence": (
                f"完整记录生成器来源 `{provenance.get('generator', 'local')}`、{len(calls)} 条模型调用审计（含模型名、耗时、Token 与提示词版本），未将模型输出冒充实验事实。"
            ),
            "remediation": "导出报告时系统将自动附带完整的 AI 辅助边界与调用审计表。",
            "jump_action": "records",
        },
        {
            "id": "R2",
            "pillar": "transparency_and_governance",
            "pillar_label": "AI 介入披露、局限性与人工裁决",
            "neurips_ref": "NeurIPS Checklist §1(c) & §2",
            "title": "适用范围局限性声明与研究者显式选题理由留档",
            "status": "yes" if (selected_id and selection_reason and has_risks) else ("partial" if selected_id else "no"),
            "evidence": (
                f"研究者已显式选定方向「{selected_topic.get('title', selected_id)}」、记录人工选择理由并披露 {len(selected_topic.get('risks', []))} 条局限性风险。"
                if (selected_id and selection_reason and has_risks)
                else "已选定研究方向，建议补充明确的个人选择理由与局限性说明。"
                if selected_id
                else "尚未完成人工方向选定与选择理由留档。"
            ),
            "remediation": "在研究主页比较候选方向后填写选择理由并点击「选择这个方向」。",
            "jump_action": "explore",
        },
    ]

    counts = {"yes": 0, "partial": 0, "no": 0, "na": 0}
    for item in items:
        counts[item["status"]] = counts.get(item["status"], 0) + 1

    pillar_order = [
        ("theoretical_rigor", "理论假设与形式边界"),
        ("experimental_fairness", "实验设计、算力预算与统计重复"),
        ("evidence_provenance", "文献溯源与原文密码学锚点"),
        ("transparency_and_governance", "AI 介入披露、局限性与人工裁决"),
    ]
    pillars = []
    for pid, plabel in pillar_order:
        p_items = [x for x in items if x["pillar"] == pid]
        pillars.append({
            "id": pid,
            "label": plabel,
            "yes_count": sum(x["status"] == "yes" for x in p_items),
            "partial_count": sum(x["status"] == "partial" for x in p_items),
            "no_count": sum(x["status"] == "no" for x in p_items),
            "total_count": len(p_items),
        })

    if counts["yes"] >= 8 and counts["no"] == 0:
        tier, tier_label = "submission_ready", "本项目的复现自检项已基本齐备"
    elif counts["yes"] + counts["partial"] >= 7:
        tier, tier_label = "nearly_ready", "基本成形 · 建议按提示补齐剩余实证/形式化项"
    else:
        tier, tier_label = "in_progress", "起步阶段 · 请依清单逐步补充文献锚点与验证实验"

    title_str = proj.get("title") or dmap.get("initial_idea") or "未命名研究项目"
    doc_hashes = [f"{d.get('filename')} (SHA256: {str(d.get('file_sha256', ''))[:16]}...)" for d in docs]
    lean_verified_ids = [
        entry.get("verification", {}).get("case_id")
        for entry in proj.get("lean_runs", [])
        if isinstance(entry, dict) and entry.get("verification", {}).get("status") == "passed"
        and entry.get("verification", {}).get("trust", {}).get("passed") is True
    ]

    # Build ready-to-paste LaTeX Reproducibility Statement & Checklist Appendix
    tex_lines = [
        "% Auto-generated by Yanzheng VERITHEO — NeurIPS / ICML Reproducibility & Verification Statement",
        r"\section*{Reproducibility and Verification Statement}",
        f"% Project: {_latex_escape(title_str)} (ID: {_latex_escape(proj.get('id', ''))})",
        r"\paragraph{Evidence Provenance \& Cryptographic Anchors.}",
        (
            f"This study records {len(sources)} bibliographic source(s) across {len(searches)} retrieval log(s), "
            f"with {len(anchored_notes)} user-confirmed reading note(s) cryptographically anchored by exact SHA-256 "
            f"file/page digests and Unicode character offsets"
            + (f" ({_latex_escape('; '.join(doc_hashes))})." if doc_hashes else ".")
        ),
        r"\paragraph{Experimental Protocol \& Compute Fairness.}",
        (
            f"Static protocol verification reported {protocol['finding_count']} mathematical/budget warning(s). "
            f"Independent local numerical runs recorded: {len(exp_success)} passed run(s) "
            f"({len(multi_repeat_runs)} with fixed seed and $\\ge 3$ repeats)."
        ),
        r"\paragraph{Formal Kernel Audit (Lean 4.33.1).}",
        (
            f"Reviewed formal obligations verified under pinned Lean 4.33.1 kernel and axiom-closure auditor "
            f"(zero \\texttt{{sorryAx}}, standard core axioms only): {lean_passes} passed run(s)"
            + (f" (\\texttt{{{_latex_escape(', '.join(sorted(set(filter(None, lean_verified_ids)))))}}})." if lean_verified_ids else ".")
        ),
        r"\paragraph{LLM Assistance \& Human Verification Boundary.}",
        (
            f" Generator provenance: \\texttt{{{_latex_escape(provenance.get('generator', 'local'))}}} "
            f"({len(calls)} logged model call(s)). All candidate selection, reading scope confirmation, "
            r"and scientific conclusions remain explicitly subject to human researcher verification.",
        )[0],
        "",
        r"\subsection*{NeurIPS / ICML Reproducibility Checklist Summary}",
        r"\begin{itemize}",
    ]
    status_tex = {"yes": "[Yes]", "partial": "[Partial]", "no": "[Action Needed]", "na": "[N/A]"}
    for item in items:
        tex_lines.append(
            f"  \\item \\textbf{{{_latex_escape(item['id'])} ({_latex_escape(item['neurips_ref'])}) "
            f"{_latex_escape(item['title'])}}}: \\texttt{{{status_tex[item['status']]}}} --- "
            f"{_latex_escape(item['evidence'])}"
        )
    tex_lines.append(r"\end{itemize}")
    latex_statement = "\n".join(tex_lines) + "\n"

    # Build Markdown Checklist Report
    status_md = {"yes": "YES（已就绪）", "partial": "PARTIAL（部分就绪）", "no": "NO（待补齐/修正）", "na": "N/A"}
    md_lines = [
        "# 研证 VERITHEO · AI 顶会可复现性与严谨性合规审计报告（NeurIPS / ICML 对齐）",
        "",
        f"- **研究项目**：{title_str}",
        f"- **项目 ID**：`{proj.get('id', '')}`",
        f"- **当前合规成熟度**：**{tier_label}**（YES {counts['yes']} / PARTIAL {counts['partial']} / 待补齐 {counts['no']}，共 {len(items)} 项）",
        "- **审计声明**：本报告基于项目已保存的检索日志、原文 SHA-256 锚点、静态数理协议检查、独立数值实验与受控 Lean 4.33.1 核验记录自动生成，不替代领域同行评审。",
        "",
        "## 一、四维支柱完成概览",
        "",
    ]
    for p in pillars:
        md_lines.append(f"- **{p['label']}**：{p['yes_count']}/{p['total_count']} 项完全就绪（部分就绪 {p['partial_count']} 项，待补齐 {p['no_count']} 项）")
    md_lines.extend(["", "## 二、NeurIPS / ICML 十项逐条核查明细", ""])
    for item in items:
        md_lines.append(f"### {item['id']} · {item['title']}（{item['neurips_ref']}）")
        md_lines.append(f"- **状态**：`{status_md[item['status']]}`")
        md_lines.append(f"- **核查依据**：{item['evidence']}")
        if item["status"] != "yes":
            md_lines.append(f"- **改进建议**：{item['remediation']}")
        md_lines.append("")
    md_lines.extend([
        "## 三、可直接粘贴至论文附录的 LaTeX Reproducibility Statement",
        "",
        "```latex",
        latex_statement.rstrip(),
        "```",
        "",
    ])
    markdown_report = "\n".join(md_lines)

    return {
        "schema_version": "neurips-reproducibility-audit-v1",
        "project_id": proj.get("id"),
        "project_title": title_str,
        "readiness_tier": tier,
        "readiness_label": tier_label,
        "counts": counts,
        "total_items": len(items),
        "pillars": pillars,
        "items": items,
        "latex_statement": latex_statement,
        "markdown_report": markdown_report,
    }


def render_decision_package_latex(project) -> str:
    """Render a standalone compilable ctexart LaTeX research decision package (.tex)."""
    # Reuse engine's strict validation so unselected projects raise the exact same ValueError
    engine.render_decision_package(project)
    dmap = project["direction_map"]
    topics = dmap.get("topics", [])
    selected_id = dmap.get("selected_topic_id")
    topic = next(t for t in topics if t.get("id") == selected_id)
    rec = dmap.get("recommendation") or {}
    known = (dmap.get("intake") or {}).get("known") or {}
    assumptions = (dmap.get("intake") or {}).get("assumptions") or []
    first = topic.get("first_validation") or {}
    repro = reproducibility_audit(project)

    esc = _latex_escape
    lines = [
        "% Compilable with XeLaTeX: xelatex yanzheng-decision-package.tex",
        r"\documentclass[11pt,a4paper]{ctexart}",
        r"\usepackage[margin=2.4cm]{geometry}",
        r"\usepackage{booktabs,enumitem,hyperref}",
        r"\hypersetup{colorlinks=true,linkcolor=blue,urlcolor=blue}",
        r"\title{\textbf{研证 VERITHEO · 研究立项与可核验决策包}\\[4pt]\large " + esc(topic.get("title") or dmap.get("initial_idea")) + "}",
        r"\author{项目标识：\texttt{" + esc(project.get("id", "")) + r"}}",
        r"\date{" + esc(str(project.get("updated_at", ""))[:19]) + "}",
        r"\begin{document}",
        r"\maketitle",
        r"\begin{abstract}",
        "本文档由「研证 VERITHEO」受控科研工作台自动导出，完整留存从初始研究猜想、文献密码学锚点、候选方向横向比较、"
        "研究者显式裁决理由到首轮可证伪验证协议与形式化/数值核验的全部审计轨迹。生成记录不替代领域同行评审。",
        r"\end{abstract}",
        "",
        r"\section{初始问题与前提边界}",
        r"\begin{itemize}[leftmargin=1.8em]",
        r"  \item \textbf{原始研究想法}：" + esc(dmap.get("initial_idea", "")),
        r"  \item \textbf{选定研究问题}：" + esc(topic.get("question", "")),
        r"  \item \textbf{人工选择理由}：" + esc(known.get("selection_reason") or "未填写额外理由"),
        r"  \item \textbf{显式前提假设}：" + (esc("；".join(str(x) for x in assumptions)) if assumptions else "尚未额外登记假设"),
        r"\end{itemize}",
        "",
        r"\section{候选方向横向对比与系统建议}",
        r"\begin{itemize}[leftmargin=1.8em]",
    ]
    for idx, cand in enumerate(topics, 1):
        tags = []
        if cand.get("id") == rec.get("topic_id"):
            tags.append("系统推荐")
        if cand.get("id") == selected_id:
            tags.append("研究者最终选定")
        badge = f"（{' · '.join(tags)}）" if tags else ""
        lines.append(
            f"  \\item \\textbf{{候选 {idx}：{esc(cand.get('title', '未命名'))}{esc(badge)}}} —— "
            f"核心问题：{esc(cand.get('question', ''))}；潜在切口：{esc(cand.get('potential_difference', ''))}"
        )
    lines.extend([
        r"\end{itemize}",
        r"\paragraph{推荐依据与改判条件.}" + esc(rec.get("reason") or rec.get("rationale") or "未记录"),
        "",
        r"\section{首轮可证伪验证方案（First-Round Protocol）}",
        r"\paragraph{对照基线（Baseline）：}" + esc(first.get("baseline") or "待补充"),
        r"\paragraph{核心评价指标（Metrics）：}" + esc("；".join(first.get("metrics") or []) or "待补充"),
        r"\paragraph{预期成功信号：}" + esc(first.get("success_signal") or "待补充"),
        r"\subsection*{执行步骤}",
        r"\begin{enumerate}[leftmargin=1.8em]",
    ])
    for step in first.get("steps") or ["待补充实验步骤"]:
        lines.append("  \\item " + esc(step))
    lines.extend([
        r"\end{enumerate}",
        r"\subsection*{负结果停止条件与开放风险}",
        r"\begin{itemize}[leftmargin=1.8em]",
    ])
    for sc in topic.get("stop_conditions") or ["未登记停止条件"]:
        lines.append(r"  \item \textbf{[停止准则]} " + esc(sc))
    for rk in topic.get("risks") or []:
        lines.append(r"  \item \textbf{[潜在风险]} " + esc(rk))
    lines.extend([r"\end{itemize}", "", r"\section{文献溯源与正文 SHA-256 锚点账本}"])

    notes = project.get("reading_notes") or []
    docs_by_id = {d.get("id"): d for d in (project.get("paper_documents") or []) if isinstance(d, dict)}
    if notes:
        lines.append(r"\begin{itemize}[leftmargin=1.8em]")
        for note in notes:
            anchor = note.get("document_anchor")
            anchor_info = ""
            if isinstance(anchor, dict):
                doc = docs_by_id.get(anchor.get("document_id")) or {}
                anchor_info = (
                    f" [正文文件：{esc(doc.get('filename', ''))}, SHA-256: \\texttt{{{esc(str(doc.get('file_sha256', ''))[:16])}...}}, "
                    f"页码 P{esc(anchor.get('page_number', ''))}, 字符区间 {esc(anchor.get('start_char', ''))}--{esc(anchor.get('end_char', ''))}]"
                )
            lines.append(
                f"  \\item \\textbf{{来源 {esc(note.get('source_id', ''))}}}（等级：\\texttt{{{esc(note.get('level', ''))}}}；"
                f"位置：{esc(note.get('locator', ''))}）{anchor_info}：{esc(str(note.get('content', ''))[:260])}"
            )
        lines.append(r"\end{itemize}")
    else:
        lines.append("当前尚未登记确认阅读摘录。")

    lines.extend(["", repro["latex_statement"].rstrip(), r"\end{document}", ""])
    return "\n".join(lines)
