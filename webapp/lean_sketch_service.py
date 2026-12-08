"""Direction 3 & Phase 2.3: Controlled Parameterized Lean 4 Sketch-to-Tactic Verifier.

Synthesizes bounded, import-free Lean 4 theorems from validated numerical/structural slots
and verifies them with the pinned Lean 4.33.1 kernel + precompiled Audit.olean axiom-closure auditor.
Never accepts raw Lean code, shell commands, imports, axioms, or sorry tokens.
"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
import time
import uuid

import lean_service
import lean_worker

ALLOWED_TACTICS = ("omega", "decide")
FORBIDDEN_TOKENS = ("sorry", "axiom", "constant", "unsafe", "partial", "extern", "implemented_by", "IO.", "System.", "import ")

SKETCH_TEMPLATES = {
    "pass_budget_compare": {
        "id": "pass_budget_compare",
        "title": "随机子空间迭代算子调用预算单调性核验",
        "domain": "随机数值线性代数 · 算力公平性",
        "description": "输入矩阵目标秩 k、过采样宽度 p 以及两组幂迭代轮数 q_low / q_high，由 Lean 4 内核形式化判定总算子开销 (k+p)(2q+2) 的严格大小关系。",
        "defaults": {"template": "pass_budget_compare", "k": 16, "p": 8, "q_low": 0, "q_high": 2, "tactic": "omega"},
    },
    "grid_cardinality_check": {
        "id": "grid_cardinality_check",
        "title": "多维实验参数网格笛卡尔积精确计数核验",
        "domain": "实验设计协议 · 防漏乘核查",
        "description": "输入三个实验超参维度的取值个数 d1, d2, d3 与重复次数 repeats，核验声称的总运行次数 claimed_total 是否精确等于 d1 × d2 × d3 × repeats。",
        "defaults": {"template": "grid_cardinality_check", "d1": 3, "d2": 3, "d3": 3, "repeats": 3, "claimed_total": 81, "tactic": "decide"},
    },
    "error_budget_split": {
        "id": "error_budget_split",
        "title": "两阶段近似与截断误差预算全称上界核验（∀ total）",
        "domain": "两阶段误差分解 · 三角不等式",
        "description": "以万分比整数尺度（bps）输入第一阶段近似误差上界 e1、第二阶段截断误差上界 e2 与总目标容忍度 tol，证明全称蕴含命题 ∀ total, total ≤ e1 + e2 → total ≤ tol。",
        "defaults": {"template": "error_budget_split", "stage1_bps": 120, "stage2_bps": 80, "target_tol_bps": 250, "tactic": "omega"},
    },
    "lora_param_compression": {
        "id": "lora_param_compression",
        "title": "LoRA 低秩适配参数量严格压缩界核验",
        "domain": "大模型高效微调 · 参数预算",
        "description": "输入权重矩阵行列维数 d_rows × d_cols 与 LoRA 秩 lora_r，由 Lean 4 内核判定低秩分解参数量 (d_rows + d_cols) × r 是否严格小于全量参数 d_rows × d_cols。",
        "defaults": {"template": "lora_param_compression", "d_rows": 64, "d_cols": 64, "lora_r": 8, "tactic": "decide"},
    },
}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _int_param(val, name: str, low: int, high: int) -> int:
    if type(val) is not int or not low <= val <= high:
        raise ValueError(f"{name} 必须是 {low} 至 {high} 的整数。")
    return val


def list_templates():
    return {
        "toolchain": lean_worker.TOOLCHAIN,
        "allowed_tactics": list(ALLOWED_TACTICS),
        "templates": [copy.deepcopy(SKETCH_TEMPLATES[k]) for k in (
            "pass_budget_compare", "grid_cardinality_check", "error_budget_split", "lora_param_compression"
        )],
    }


def validate_and_synthesize(raw: dict):
    if not isinstance(raw, dict):
        raise ValueError("Lean 草稿参数必须是 JSON 对象；不接受原始代码。")
    tid = raw.get("template", "pass_budget_compare")
    if not isinstance(tid, str) or tid not in SKETCH_TEMPLATES:
        raise ValueError("不支持的受控形式化模板标识。")
    allowed_keys = set(SKETCH_TEMPLATES[tid]["defaults"])
    if set(raw) - allowed_keys:
        raise ValueError(f"模板 {tid} 包含未授权字段；严禁注入原始代码或外部指令。")

    cfg = copy.deepcopy(SKETCH_TEMPLATES[tid]["defaults"])
    cfg.update(copy.deepcopy(raw))
    tactic = cfg.get("tactic", "omega")
    if tactic not in ALLOWED_TACTICS:
        raise ValueError("仅允许受控白名单证明战术：omega 或 decide。")

    target = "VeritheoSketch.synthesized_obligation"
    proof = tactic
    if tid == "pass_budget_compare":
        k = _int_param(cfg["k"], "k", 1, 512)
        p = _int_param(cfg["p"], "p", 0, 256)
        q_low = _int_param(cfg["q_low"], "q_low", 0, 12)
        q_high = _int_param(cfg["q_high"], "q_high", 0, 12)
        stmt = f"(2 * {q_low} + 2 < 2 * {q_high} + 2) ∧ (({k} + {p}) * (2 * {q_low} + 2) < ({k} + {p}) * (2 * {q_high} + 2))"
        holds = q_low < q_high
        if tactic == "omega" and holds:
            proof = "constructor <;> omega"
    elif tid == "grid_cardinality_check":
        d1 = _int_param(cfg["d1"], "d1", 1, 50)
        d2 = _int_param(cfg["d2"], "d2", 1, 50)
        d3 = _int_param(cfg["d3"], "d3", 1, 50)
        rep = _int_param(cfg["repeats"], "repeats", 1, 20)
        tot = _int_param(cfg["claimed_total"], "claimed_total", 1, 500000)
        stmt = f"{d1} * {d2} * {d3} * {rep} = {tot}"
        holds = d1 * d2 * d3 * rep == tot
    elif tid == "error_budget_split":
        e1 = _int_param(cfg["stage1_bps"], "stage1_bps", 0, 100000)
        e2 = _int_param(cfg["stage2_bps"], "stage2_bps", 0, 100000)
        tol = _int_param(cfg["target_tol_bps"], "target_tol_bps", 0, 200000)
        stmt = f"∀ (total : Nat), total ≤ {e1} + {e2} → total ≤ {tol}"
        if tactic != "omega":
            raise ValueError("此全称命题使用 omega。")
        holds = e1 + e2 <= tol
        proof = ("intro total h_tri\n  omega" if holds else
                 f"intro h\n  have h_bound := h ({e1} + {e2}) (Nat.le_refl _)\n  omega")
    else:
        dr = _int_param(cfg["d_rows"], "d_rows", 8, 8192)
        dc = _int_param(cfg["d_cols"], "d_cols", 8, 8192)
        lr = _int_param(cfg["lora_r"], "lora_r", 1, 1024)
        stmt = f"({dr} + {dc}) * {lr} < {dr} * {dc}"
        holds = (dr + dc) * lr < dr * dc

    verified_statement = stmt if holds else f"¬ ({stmt})"
    body = f"namespace VeritheoSketch\n\ntheorem synthesized_obligation :\n    {verified_statement} := by\n  {proof}\n\nend VeritheoSketch\n"
    for bad in FORBIDDEN_TOKENS:
        if bad in body:
            raise ValueError("合成定理触发安全词拦截。")

    return cfg, target, stmt, body, holds


def verify_sketch(raw: dict, *, timeout_seconds: float = 10.0):
    """Synthesize and verify a parameterized obligation in the real Lean 4.33.1 kernel."""
    cfg, target, stmt, theorem_body, verify_positive = validate_and_synthesize(raw)
    started = time.perf_counter()

    record = {
        "schema_version": "lean-sketch-run-v2",
        "id": uuid.uuid4().hex,
        "created_at": _now(),
        "template_id": cfg["template"],
        "template_title": SKETCH_TEMPLATES[cfg["template"]]["title"],
        "parameters": cfg,
        "target": target,
        "statement": stmt,
        "checked_polarity": "claim" if verify_positive else "negation",
        "synthesized_lean": theorem_body,
        "synthesized_sha256": lean_worker.sha256(theorem_body.encode("utf-8")),
        "status": "unavailable",
        "elaborated_type": None,
        "trust": lean_worker._blank_trust(),
        "diagnostics": [],
        "duration_ms": 0.0,
        "auditor_olean_cached": False,
    }

    if not lean_service._RUN_LOCK.acquire(blocking=False):
        record["status"] = "busy"
        record["error_code"] = "sketch_busy"
        record["duration_ms"] = round((time.perf_counter() - started) * 1000, 3)
        return record

    try:
        env_info = lean_worker.probe_environment()
        if not env_info.get("available"):
            record["status"] = "unavailable"
            record["error_code"] = env_info.get("error_code", "toolchain_missing")
            record["duration_ms"] = round((time.perf_counter() - started) * 1000, 3)
            return record

        # Verify Audit.lean hash against reviewed-sources.json before reusing Audit.olean
        cases = lean_worker.load_cases()
        any_case = next(iter(cases.values()))
        reviewed_files = lean_worker.reviewed_sources(any_case)
        binary = lean_worker._lean_candidate()
        cache_info = lean_worker._ensure_audit_cache(binary, reviewed_files, timeout_seconds=lean_worker.AUDITOR_BUILD_SECONDS)
        record["auditor_olean_cached"] = bool(cache_info.get("cache_hit"))
        if not cache_info.get("available"):
            record["status"] = "unavailable"
            record["error_code"] = "auditor_cache_unavailable"
            record["duration_ms"] = round((time.perf_counter() - started) * 1000, 3)
            return record

        marker = f'#eval IO.FS.writeFile "{lean_worker.READY_FILENAME}" "{lean_worker.READY_CONTENT}"'
        full_unit = f"import Audit\n\n{marker}\n\n{theorem_body.rstrip()}\n\n#yanzheng_audit {target}\n"
        execution = lean_worker._compile(full_unit, binary, timeout_seconds, audit_cache_dir=cache_info["cache_dir"])

        result = {"execution": {}, "formal_statement": {}, "trust": lean_worker._blank_trust(), "diagnostics": []}
        status, code = lean_worker.audit_execution(result, execution, target)
        record.update(status=status, trust=result["trust"], diagnostics=result["diagnostics"],
                      elaborated_type=result["formal_statement"].get("elaborated"))
        record["execution"] = {key: result["execution"].get(key) for key in
                               ("case_started", "timeout_phase", "preparation_duration_ms", "case_duration_ms", "exit_code")}
        if code:
            record["error_code"] = code
            record["trust"]["passed"] = False
        if status == "passed" and not verify_positive:
            record["status"] = "refuted"
        record["duration_ms"] = round((time.perf_counter() - started) * 1000, 3)
        return record
    except (ValueError, TypeError, AttributeError, KeyError, OSError):
        record.update(status="error", error_code="invalid_verification_result", trust=lean_worker._blank_trust())
        return record
    finally:
        record["duration_ms"] = round((time.perf_counter() - started) * 1000, 3)
        lean_service._RUN_LOCK.release()
