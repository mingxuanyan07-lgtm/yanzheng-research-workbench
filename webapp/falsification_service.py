"""Direction 1 & Direction 4: Falsification-First Counterexample Probes & Negative-Result Pitfall Ledger.

1. Finite-Dimensional Counterexample Engine:
   Constructs deterministic NumPy witness matrices/objectives (with SHA-256 digests) that falsify
   over-generalized mathematical or experimental claims (repeated singular values, step-size > 2/L,
   noisy overparameterized rank inflation, and high-coherence uniform sampling blindspots).
2. Optional Red-Team Adversarial Referee:
   Challenges candidate claims for sycophancy, missing boundary conditions, and compute unfairness
   without mutating confirmed user directions or theory cards.
3. Cross-Project Negative-Result & Pitfall Ledger:
   Aggregates rejected proposals, mathematical protocol traps, failed formal/numerical runs, and
   curated historical pitfalls across the workspace, alerting active projects before repeating mistakes.
"""

import copy
from datetime import datetime, timezone
import hashlib
import json
import math
import re
import uuid

import verification_pipeline

RED_TEAM_PROMPT_VERSION = "veritheo-redteam-v1"

OVERCLAIM_PATTERNS = (
    (
        "universal_superiority",
        re.compile(r"(总是优于|全面优于|普遍优于|在所有.{0,8}下均|任意矩阵.{0,8}收敛|无条件收敛)", re.I),
        "检测到全称优势断言（如“普遍优于 / 任意矩阵收敛”），缺少光滑度、谱间隙或相干度前置条件。",
        "收窄全称量词，显式补齐成立的充分条件（例如 κ 上界、不相干假设 μ(A) 或固定算子预算）。",
    ),
    (
        "tuning_free_claim",
        re.compile(r"(无需调参|零超参|完全免调参|自适应一切步长)", re.I),
        "检测到“无需调参”表述；数值方法在重尾噪声或极端条件数下通常存在隐式阈值依赖。",
        "明确默认超参数在何种尺度/噪声比下失效，并在首轮验证中加入病态边界压力测试。",
    ),
    (
        "zero_error_expectation",
        re.compile(r"(误差为零|残差\s*=\s*0|100%\s*精确恢复|零泛化误差)", re.I),
        "检测到“零误差 / 100% 恢复”绝对化预期；在截断秩 k < rank(A) 或含观测噪声时数学上不可达。",
        "将成功信号改为相对精确谱截断下界（Eckart-Young）或噪声下界的比值区间。",
    ),
)

CURATED_CANONICAL_PITFALLS = [
    {
        "id": "canon-pitfall-rsvd-budget",
        "category": "protocol_math_trap",
        "category_label": "算力预算失衡陷阱",
        "title": "将不同幂迭代轮数 q=0/1/2 混称为“相同矩阵访问预算”",
        "domain_tags": ["svd", "低秩", "随机", "幂迭代", "预算"],
        "symptom": "在实验方案中声称在严格相同的矩阵乘法次数下比较 q=0、q=1、q=2 的重构精度。",
        "root_cause": "稠密随机子空间迭代每增加 1 轮 q 需额外执行 A^T 与 A 两次乘法（总访问 2q+2 次：2, 4, 6 次），并非等算力对照。",
        "prevention": "按 (k+p)×(2q+2) 等总算子开销对齐基线，或按 q 分组单列精度—耗时帕累托前沿（可由 Lean 引理 rsvd_pass_budget 核验）。",
        "witness_ref": "Lean 4: rsvd_pass_budget · HMT 2011 §4.5",
    },
    {
        "id": "canon-pitfall-pca-single-metric",
        "category": "counterexample_witness",
        "category_label": "退化谱反例陷阱",
        "title": "在重奇异值/平坦谱平台上仅凭单向量方差偏离评判子空间质量",
        "domain_tags": ["pca", "主成分", "奇异值", "子空间", "谱"],
        "symptom": "使用 | ||A^T z_i||_2 - σ_i | 或错误公式 ||Z^T u_i|| 作为唯一主成分收敛判据。",
        "root_cause": "当 σ_1 = σ_2（如 diag(10,10,1)）时，正交旋转后的基向量都是精确最优解，但与原基逐列夹角可任意偏转；反之平坦谱上单列达标仍可漏掉整块能量。",
        "prevention": "同时报告投影 Frobenius 残差 ||A - ZZ^T A||_F、谱范数残差 ||A - ZZ^T A||_2 与逐方向瑞利商。",
        "witness_ref": "Lean 4: pca_variance_gap_witness · Musco & Musco 2015 Thm 1",
    },
    {
        "id": "canon-pitfall-grid-miscount",
        "category": "protocol_math_trap",
        "category_label": "实验配置漏乘陷阱",
        "title": "多维参数笛卡尔积口算漏乘导致算力与耗时预算低估",
        "domain_tags": ["网格", "配置", "实验", "参数", "repeats"],
        "symptom": "3 类数据集 × 3 组秩 k × 3 组过采样 p × 3 组幂迭代 q 被误写为 45 组配置（实际为 81 组，乘重复次数后差近一倍）。",
        "root_cause": "大语言模型在长文本规划中极易出现组合数心算幻觉，导致首轮实验超时。",
        "prevention": "由静态协议核查器自动重算各维基数乘积，并与首轮时间上限交叉校验。",
        "witness_ref": "Lean 4: experiment_grid_count · Stage-03 Protocol Gate",
    },
    {
        "id": "canon-pitfall-lora-rank-inflation",
        "category": "counterexample_witness",
        "category_label": "过参数化过拟合陷阱",
        "title": "小样本含噪微调中盲目增大 LoRA 秩 r 导致测试集泛化恶化",
        "domain_tags": ["lora", "微调", "秩", "rank", "过拟合", "泛化", "大模型"],
        "symptom": "默认假设“LoRA 秩 r 越大，模型表达力越强，下游测试准确率必然单调上升”。",
        "root_cause": "当真实任务增量秩 r* 较低而训练样本含噪时，过大的秩 r 会拟合观测噪声空间，训练损失下降但测试误差反升。",
        "prevention": "在微实验工作台运行 lora_rank 模板，扫描 r ∈ {2, 6, 12, 24} 观测偏差—方差拐点。",
        "witness_ref": "Micro-Benchmark: lora_rank · Probe F3",
    },
]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _project_text_blob(project) -> str:
    dmap = project.get("direction_map") or {}
    form = project.get("intake_form") or {}
    card = (project.get("theory") or {}).get("card") or {}
    return json.dumps({
        "idea": form.get("initial_idea", dmap.get("initial_idea", "")),
        "context": form.get("context", ""),
        "topics": dmap.get("topics", []),
        "card": card,
    }, ensure_ascii=False).lower()


def _build_numerical_probes(blob: str):
    import numpy as np

    probes = []

    # Probe F1: Repeated singular value / subspace non-uniqueness & spectral plateau witness
    mat_a = np.diag([10.0, 10.0, 1.0])
    theta = math.pi / 4.0
    z_rot = np.array([
        [math.cos(theta), -math.sin(theta)],
        [math.sin(theta), math.cos(theta)],
        [0.0, 0.0],
    ], dtype=np.float64)
    proj_err = float(np.linalg.norm(mat_a - (z_rot @ z_rot.T) @ mat_a, "fro"))
    opt_err = 1.0
    basis_align = float(abs(z_rot[0, 0]))
    f1_hit = any(k in blob for k in ("pca", "主成分", "奇异值", "svd", "子空间", "特征向量"))
    probes.append({
        "id": "F1_subspace_degeneracy",
        "code": "F1",
        "title": "重奇异值子空间旋转退化探针",
        "target_claim": "“单向量对齐度或单一谱残差足以唯一刻画低秩子空间最优性”",
        "relevance": "high" if f1_hit else "reference",
        "falsified": True,
        "witness_construction": "A = diag(10, 10, 1)，取 45° 旋转正交基 Z = R(π/4)[:, :2]",
        "witness_sha256": _sha256_bytes(np.ascontiguousarray(mat_a, dtype="<f8").tobytes()),
        "observed_metrics": {
            "subspace_frobenius_residual": round(proj_err, 8),
            "exact_eckart_young_optimum": opt_err,
            "single_vector_canonical_cosine": round(basis_align, 6),
        },
        "verdict": (
            f"子空间投影残差精确达到全局最优 {proj_err:.4f}，但单列基向量与标准特征基夹角余弦仅为 {basis_align:.4f}（偏离 45°）——"
            "证伪无谱间隙假设（σ_k = σ_{k+1}）下的逐向量唯一收敛判据。"
        ),
        "recommended_guard": "显式加入谱间隙假设 σ_k > σ_{k+1}，或改用旋转不变的子空间投影范数 ||(I - ZZ^T)A||。",
    })

    # Probe F2: Ill-conditioned fixed step-size divergence above 2/L
    hess = np.diag([100.0, 1.0])
    x0 = np.array([1.0, 1.0], dtype=np.float64)
    f0 = float(0.5 * x0 @ (hess @ x0))
    x_bad = x0.copy()
    eta_bad = 0.021  # > 2/L = 0.02
    for _ in range(15):
        x_bad = x_bad - eta_bad * (hess @ x_bad)
    f_bad = float(0.5 * x_bad @ (hess @ x_bad))
    x_safe = x0.copy()
    eta_safe = 0.01  # = 1/L
    for _ in range(15):
        x_safe = x_safe - eta_safe * (hess @ x_safe)
    f_safe = float(0.5 * x_safe @ (hess @ x_safe))
    f2_hit = any(k in blob for k in ("优化", "步长", "学习率", "梯度", "收敛", "sgd", "adam", "gd", "训练"))
    probes.append({
        "id": "F2_stepsize_instability",
        "code": "F2",
        "title": "病态曲率固定步长越界发散探针",
        "target_claim": "“固定常数步长在凸目标上稳定下降，无需显式估计最大曲率 L”",
        "relevance": "high" if f2_hit else "reference",
        "falsified": f_bad > f0 * 10.0,
        "witness_construction": "f(x)=0.5 x^T diag(100, 1) x (L=100, μ=1)，对比 η=0.021 (>2/L) 与 η=0.01 (=1/L) 迭代 15 步",
        "witness_sha256": _sha256_bytes(np.ascontiguousarray(hess, dtype="<f8").tobytes()),
        "observed_metrics": {
            "initial_objective": round(f0, 4),
            "step_0021_after_15_iters": round(f_bad, 4),
            "step_0010_after_15_iters": round(f_safe, 6),
            "explosion_factor": round(f_bad / f0, 2),
        },
        "verdict": (
            f"步长仅超出 2/L 阈值 5%（η=0.021），15 步内目标值即从 {f0:.1f} 发散飙升至 {f_bad:.1f}（膨胀 {f_bad/f0:.1f} 倍），"
            f"而合规步长 η=1/L 稳定降至 {f_safe:.4f}。"
        ),
        "recommended_guard": "任何涉及一阶优化的命题或实验必须指明光滑常数 L 估计方法、线搜索回退或步长安全区间 η ∈ (0, 2/L)。",
    })

    # Probe F3: Over-parameterized rank inflation under finite noisy observations
    rng = np.random.default_rng(20261130)
    d_dim, r_star, n_obs = 24, 2, 32
    u0, _ = np.linalg.qr(rng.standard_normal((d_dim, r_star)), mode="reduced")
    v0, _ = np.linalg.qr(rng.standard_normal((d_dim, r_star)), mode="reduced")
    w_true = (u0 * np.array([3.0, 1.5])) @ v0.T
    x_obs = rng.standard_normal((n_obs, d_dim)) / math.sqrt(d_dim)
    y_obs = x_obs @ w_true + 0.22 * rng.standard_normal((n_obs, d_dim)) / math.sqrt(d_dim)
    w_ols, _, _, _ = np.linalg.lstsq(x_obs, y_obs, rcond=1e-8)
    u_h, s_h, vt_h = np.linalg.svd(w_ols, full_matrices=False)
    w_r2 = (u_h[:, :2] * s_h[:2]) @ vt_h[:2, :]
    w_r16 = (u_h[:, :16] * s_h[:16]) @ vt_h[:16, :]
    norm_true = float(np.linalg.norm(w_true, "fro"))
    err_r2 = float(np.linalg.norm(w_r2 - w_true, "fro") / norm_true)
    err_r16 = float(np.linalg.norm(w_r16 - w_true, "fro") / norm_true)
    f3_hit = any(k in blob for k in ("lora", "微调", "泛化", "过拟合", "参数", "秩", "rank", "模型"))
    probes.append({
        "id": "F3_rank_overfitting",
        "code": "F3",
        "title": "含噪有限样本下秩膨胀过拟合探针",
        "target_claim": "“增大低秩近似/微调秩预算 r 总能单调降低下游预测误差”",
        "relevance": "high" if f3_hit else "reference",
        "falsified": err_r16 > err_r2 * 1.4,
        "witness_construction": "真实增量秩 r*=2 (24×24)，含高斯噪声 σ=0.22 (n=32)，对比 r=2 与 r=16 恢复误差",
        "witness_sha256": _sha256_bytes(np.ascontiguousarray(w_true, dtype="<f8").tobytes()),
        "observed_metrics": {
            "matched_rank_r2_test_error": round(err_r2, 4),
            "inflated_rank_r16_test_error": round(err_r16, 4),
            "generalization_degradation_ratio": round(err_r16 / max(err_r2, 1e-12), 2),
        },
        "verdict": (
            f"匹配真实秩 r=2 的测试集泛化误差为 {err_r2:.4f}，而盲目扩充至 r=16 后测试误差恶化至 {err_r16:.4f}（升高 {err_r16/err_r2:.2f} 倍）——"
            "证伪含噪小样本下“秩越大越准”的单调性假设。"
        ),
        "recommended_guard": "在实验设计中必须同时监控验证集泛化误差与有效秩谱衰减，设置过参数化停止准则。",
    })

    # Probe F4: High-coherence spiked row matrix vs. uniform subsampling
    spiked = np.zeros((60, 16), dtype=np.float64)
    spiked[0, 0] = 12.0
    bg_rng = np.random.default_rng(42)
    spiked[1:, 1:] = 0.15 * bg_rng.standard_normal((59, 15))
    total_norm = float(np.linalg.norm(spiked, "fro"))
    miss_errors = []
    lev_errors = []
    row_weights = np.sum(spiked ** 2, axis=1)
    row_probs = row_weights / float(np.sum(row_weights))
    for trial in range(40):
        t_rng = np.random.default_rng(1000 + trial)
        u_idx = t_rng.choice(60, size=6, replace=True)
        sub_u = spiked[u_idx, :] * math.sqrt(60.0 / 6.0)
        _, _, vt_u = np.linalg.svd(sub_u, full_matrices=False)
        proj_u = spiked @ vt_u[:2, :].T @ vt_u[:2, :]
        miss_errors.append(float(np.linalg.norm(spiked - proj_u, "fro") / total_norm))

        l_idx = t_rng.choice(60, size=6, replace=True, p=row_probs)
        sub_l = spiked[l_idx, :] / np.sqrt(6.0 * row_probs[l_idx, None])
        _, _, vt_l = np.linalg.svd(sub_l, full_matrices=False)
        proj_l = spiked @ vt_l[:2, :].T @ vt_l[:2, :]
        lev_errors.append(float(np.linalg.norm(spiked - proj_l, "fro") / total_norm))

    med_unif = float(np.median(miss_errors))
    med_lev = float(np.median(lev_errors))
    f4_hit = any(k in blob for k in ("采样", "核", "nystrom", "sketch", "随机", "稀疏", "离群", "杠杆"))
    probes.append({
        "id": "F4_coherence_blindspot",
        "code": "F4",
        "title": "高相干尖峰矩阵均匀子采样盲区探针",
        "target_claim": "“均匀随机行/列采样可高概率保留矩阵主能量子空间”",
        "relevance": "high" if f4_hit else "reference",
        "falsified": med_unif > 0.85 and med_lev < 0.45,
        "witness_construction": "60×16 尖峰相干矩阵（第 0 行集中 >90% 能量，相干度 μ=60），子采样 s=6 行重复 40 次",
        "witness_sha256": _sha256_bytes(np.ascontiguousarray(spiked, dtype="<f8").tobytes()),
        "observed_metrics": {
            "uniform_sampling_median_error": round(med_unif, 4),
            "leverage_sampling_median_error": round(med_lev, 4),
        },
        "verdict": (
            f"40 次均匀随机采样中位数相对误差高达 {med_unif:.4f}（频繁漏采尖峰行），"
            f"而杠杆/行范数加权采样中位数误差仅为 {med_lev:.4f}。"
        ),
        "recommended_guard": "凡使用均匀子采样的方案须声明不相干条件（Incoherence），否则应引入随机正交混洗（SRHT/Gaussian）或杠杆分加权。",
    })

    return probes


def run_falsification_probes(project):
    """Run deterministic finite-dimensional counterexample probes & overclaim scan on a project."""
    blob = _project_text_blob(project)
    probes = _build_numerical_probes(blob)
    overclaims = []
    for rule_id, regex, message, fix in OVERCLAIM_PATTERNS:
        match = regex.search(blob)
        if match:
            overclaims.append({
                "rule_id": rule_id,
                "matched_phrase": match.group(0),
                "message": message,
                "remediation": fix,
            })

    protocol = verification_pipeline.protocol_consistency_checks(project)
    high_rel_count = sum(1 for p in probes if p["relevance"] == "high")
    return {
        "schema_version": "falsification-first-v1",
        "project_id": project.get("id"),
        "evaluated_at": _now(),
        "summary": {
            "probe_count": len(probes),
            "high_relevance_probes": high_rel_count,
            "overclaim_warnings": len(overclaims),
            "protocol_trap_count": protocol["finding_count"],
        },
        "overclaim_warnings": overclaims,
        "protocol_findings": protocol["findings"],
        "probes": probes,
    }


def run_red_team_challenge(project, model_service=None, use_model: bool = False):
    """Generate Blue-Team vs. Red-Team adversarial referee challenges without mutating user choices."""
    probe_report = run_falsification_probes(project)
    dmap = project.get("direction_map") or {}
    topics = [t for t in dmap.get("topics", []) if isinstance(t, dict)]
    selected_id = dmap.get("selected_topic_id")
    focus_topic = next((t for t in topics if t.get("id") == selected_id), topics[0] if topics else None)

    challenges = []
    if focus_topic:
        fv = focus_topic.get("first_validation") or {}
        if not focus_topic.get("stop_conditions"):
            challenges.append({
                "severity": "high",
                "dimension": "可证伪性缺失",
                "challenge": f"蓝方方向「{focus_topic.get('title', '')}」未定义明确的负结果终止阈值；若实验不理想容易陷入无限调参迎合。",
                "counter_experiment": "预设硬性证伪线：例如在固定算子预算下若相对精确基线误差比 > 1.50，则立即推翻当前路线。",
            })
        if not fv.get("baseline"):
            challenges.append({
                "severity": "high",
                "dimension": "基线不对称风险",
                "challenge": "首轮验证缺少强确定性基线（如精确 SVD / 标准 1/L 梯度下降 / 全量微调），可能造成虚假有效信号。",
                "counter_experiment": "补齐同算力预算下的经典确定性基线，并记录运行耗时与随机种子。",
            })

    for oc in probe_report["overclaim_warnings"]:
        challenges.append({
            "severity": "high",
            "dimension": "全称断言迎合偏见",
            "challenge": oc["message"] + f"（命中表述：「{oc['matched_phrase']}」）",
            "counter_experiment": oc["remediation"],
        })

    for pf in probe_report["protocol_findings"]:
        challenges.append({
            "severity": "high",
            "dimension": "数理协议不一致",
            "challenge": pf["message"],
            "counter_experiment": "修正实验步骤与成功阈值后再进入实证阶段。",
        })

    for pr in probe_report["probes"]:
        if pr["relevance"] == "high":
            challenges.append({
                "severity": "medium",
                "dimension": f"退化边界反例 ({pr['code']})",
                "challenge": f"{pr['title']}：{pr['verdict']}",
                "counter_experiment": pr["recommended_guard"],
            })

    if not challenges:
        challenges.append({
            "severity": "low",
            "dimension": "极端分布压力测试",
            "challenge": "当前表述未发现明显绝对化漏洞，但仍需检验病态条件数（κ≥200）与高相干离群点下的稳定性。",
            "counter_experiment": "在实验工作台选择对应微实验模板，将条件数或噪声扰动调至上限检验性能退化斜率。",
        })

    model_critique = None
    call_record = None
    if use_model and model_service is not None and model_service.status().get("configured"):
        from model_service import ModelServiceError
        prompt_context = {
            "initial_idea": dmap.get("initial_idea", ""),
            "selected_or_top_topic": {
                "title": (focus_topic or {}).get("title", ""),
                "question": (focus_topic or {}).get("question", ""),
                "baseline": ((focus_topic or {}).get("first_validation") or {}).get("baseline", ""),
                "metrics": ((focus_topic or {}).get("first_validation") or {}).get("metrics", []),
                "assumptions": (dmap.get("intake") or {}).get("assumptions", []),
            },
        }
        messages = [
            {
                "role": "system",
                "content": (
                    "你是严苛的顶会红方审稿人（Adversarial Referee）。你的唯一职责是反驳迎合偏见、寻找蓝方研究方案中的"
                    "退化反例、隐含未声明假设与算力对比不公。只输出合法 JSON 对象，格式为："
                    '{"fatal_flaw_hypothesis": "...", "degenerate_counterexample": "...", '
                    '"unfair_baseline_risk": "...", "tightened_assumption": "..."}。不要编造任何外部论文编号或 URL。'
                ),
            },
            {
                "role": "user",
                "content": "请对以下研究立项草案执行红方证伪质询：\n" + json.dumps(prompt_context, ensure_ascii=False),
            },
        ]
        try:
            payload, call = model_service.complete(messages)
            call["prompt_version"] = RED_TEAM_PROMPT_VERSION
            call["application_status"] = "red_team_advisory"
            call["summary"] = "红方对抗审稿模型完成质询；仅作证伪参考，未自动改动研究方案。"
            model_service.record_result(call)
            call_record = call
            if isinstance(payload, dict):
                model_critique = {
                    "fatal_flaw_hypothesis": str(payload.get("fatal_flaw_hypothesis") or "")[:600],
                    "degenerate_counterexample": str(payload.get("degenerate_counterexample") or "")[:600],
                    "unfair_baseline_risk": str(payload.get("unfair_baseline_risk") or "")[:600],
                    "tightened_assumption": str(payload.get("tightened_assumption") or "")[:600],
                    "model": call.get("model") or call.get("requested_model"),
                }
        except ModelServiceError as err:
            call = copy.deepcopy(err.record)
            call["prompt_version"] = RED_TEAM_PROMPT_VERSION
            call["application_status"] = "red_team_failed"
            model_service.record_result(call)
            call_record = call

    return {
        "schema_version": "red-team-referee-v1",
        "id": uuid.uuid4().hex,
        "created_at": _now(),
        "mode": "hybrid_model_and_symbolic" if model_critique else "local_symbolic_referee",
        "focus_topic_title": (focus_topic or {}).get("title") or dmap.get("initial_idea", "当前研究想法"),
        "challenges": challenges,
        "model_critique": model_critique,
        "call_record": call_record,
        "probes_summary": probe_report["summary"],
    }


def workspace_pitfall_ledger(projects, active_project=None):
    """Direction 4: Mine negative results, rejected outputs, and traps across all workspace projects."""
    entries = []

    for item in CURATED_CANONICAL_PITFALLS:
        entries.append(copy.deepcopy(item) | {"origin": "canonical_benchmark", "project_title": "研证基准避坑案例库"})

    for proj in projects or []:
        if not isinstance(proj, dict):
            continue
        pid = proj.get("id", "")
        ptitle = proj.get("title") or (proj.get("direction_map") or {}).get("initial_idea", "未命名项目")

        # 1. Protocol math traps in this project
        proto = verification_pipeline.protocol_consistency_checks(proj)
        for finding in proto.get("findings", []):
            entries.append({
                "id": f"pit-proto-{pid}-{finding.get('rule_id')}",
                "origin": "workspace_project",
                "project_id": pid,
                "project_title": ptitle,
                "category": "protocol_math_trap",
                "category_label": "协议静态拦截",
                "title": f"[{ptitle[:22]}] {finding.get('rule_id')}",
                "domain_tags": [finding.get("rule_id", "")],
                "symptom": finding.get("message", ""),
                "root_cause": "候选验证协议违反数理下界、维度公式或参数组合计数一致性。",
                "prevention": "依据 Stage-03 协议审查提示修订实验参数网格、成功信号或访问预算说明。",
                "witness_ref": f"Project {pid[:8]}",
            })

        # 2. Theory failure records (rejected model outputs / schema or anchor violations)
        t_failures = ((proj.get("theory") or {}).get("failure_records")) or []
        for fail in t_failures[:5]:
            if not isinstance(fail, dict):
                continue
            entries.append({
                "id": f"pit-tfail-{fail.get('id', uuid.uuid4().hex[:8])}",
                "origin": "workspace_project",
                "project_id": pid,
                "project_title": ptitle,
                "category": "rejected_model_output",
                "category_label": "模型输出拒收",
                "title": f"[{ptitle[:22]}] 理论修订未通过契约/锚点校验",
                "domain_tags": ["理论", "契约", "幻觉拦截"],
                "symptom": str(fail.get("diagnostic") or fail.get("summary") or "未通过结构或引用边界检查")[:240],
                "root_cause": "模型输出引用了未导入标识符、缺失必填引理依赖或与当前上下文版本冲突。",
                "prevention": "坚持先在文献工作台锚定原文摘录，再发起受控修订。",
                "witness_ref": f"Failure {str(fail.get('id', ''))[:8]}",
            })

        # 3. User-rejected direction proposals
        decisions = ((proj.get("workflow") or {}).get("decision_history")) or []
        for dec in decisions:
            if isinstance(dec, dict) and dec.get("decision") == "rejected":
                entries.append({
                    "id": f"pit-rej-{dec.get('proposal_id', uuid.uuid4().hex[:8])}",
                    "origin": "workspace_project",
                    "project_id": pid,
                    "project_title": ptitle,
                    "category": "user_rejected_route",
                    "category_label": "人工否决路线",
                    "title": f"[{ptitle[:22]}] 研究者否决候选修订方案",
                    "domain_tags": ["人工裁决", "负结果"],
                    "symptom": f"否决原因：{str(dec.get('reason') or '未满足研究约束')[:200]}",
                    "root_cause": "候选方向与本机算力预算、时间周期或核心科学问题偏离。",
                    "prevention": "后续迭代中保留该否决理由作为负向约束，避免重复探索同一死胡同。",
                    "witness_ref": f"Proposal {str(dec.get('proposal_id', ''))[:8]}",
                })

        # 4. Failed Lean 4 formal runs (e.g. sorry / unapproved axiom / invalid equality)
        for lrun in proj.get("lean_runs", []) or []:
            ver = (lrun or {}).get("verification") or {}
            status = ver.get("status")
            trust_ok = (ver.get("trust") or {}).get("passed")
            if status in ("failed", "rejected") or trust_ok is False:
                cid = ver.get("case_id", "unknown")
                entries.append({
                    "id": f"pit-lean-{lrun.get('id', uuid.uuid4().hex[:8])}",
                    "origin": "workspace_project",
                    "project_id": pid,
                    "project_title": ptitle,
                    "category": "formal_audit_failure",
                    "category_label": "形式化证伪/拒收",
                    "title": f"[{ptitle[:22]}] Lean 4 拦截未通过案例 `{cid}`",
                    "domain_tags": ["lean", "sorry", "axiom", cid],
                    "symptom": f"内核或信任审计状态：{status}（trust.passed={trust_ok}）。",
                    "root_cause": "存在未证完 sorryAx、自定义未授权公理或代数等式不成立。",
                    "prevention": "仅采信通过完整内核类型检查且公理闭包仅含标准核心公理的形式引理。",
                    "witness_ref": f"Lean Run {str(lrun.get('id', ''))[:8]}",
                })

    active_warnings = []
    if isinstance(active_project, dict):
        active_blob = _project_text_blob(active_project)
        for entry in entries:
            if entry.get("project_id") == active_project.get("id"):
                continue
            tags = [t for t in entry.get("domain_tags", []) if t and len(t) >= 2]
            matched = [t for t in tags if t.lower() in active_blob]
            if matched:
                active_warnings.append({
                    "pitfall_id": entry["id"],
                    "title": entry["title"],
                    "matched_keywords": matched[:4],
                    "prevention": entry["prevention"],
                })

    by_cat = {}
    for e in entries:
        by_cat[e["category"]] = by_cat.get(e["category"], 0) + 1

    return {
        "schema_version": "negative-result-ledger-v1",
        "total_entries": len(entries),
        "workspace_mined_count": sum(1 for e in entries if e["origin"] == "workspace_project"),
        "canonical_count": sum(1 for e in entries if e["origin"] == "canonical_benchmark"),
        "category_counts": by_cat,
        "active_warnings": active_warnings[:6],
        "entries": entries,
    }
