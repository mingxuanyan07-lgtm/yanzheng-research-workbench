"""Bounded, declarative multi-domain scientific micro-experiment templates.

Extends numerical verification beyond Randomized SVD to cover:
1. convex_opt: First-order convex optimization (GD vs. Heavy-Ball vs. Nesterov AGD across condition numbers)
2. lora_rank: Parameter-efficient LoRA rank budget vs. noisy full-rank overfitting tradeoff
3. nystrom_kernel: Nystrom PSD kernel matrix approximation (Uniform vs. Leverage-score landmark sampling)

Security & provenance invariants match experiments.py:
- Never executes model-supplied Python, shell commands, file paths, or URLs.
- Only invokes micro_experiment_worker.py via isolated Python (-I -B) with stripped credentials.
"""

import copy
import csv
import hashlib
import io
import json
import math
import os
import subprocess
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent
WORKER = BASE / "micro_experiment_worker.py"
MAX_RUNTIME_SECONDS = 20
MAX_OUTPUT_BYTES = 1_048_576
SUITE_VERSION = "declarative-micro-bench-v1"
_RUN_LOCK = threading.Lock()
_THREAD_ENV = {key: "1" for key in (
    "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "OMP_THREAD_LIMIT",
    "MKL_NUM_THREADS", "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS",
)}

TEMPLATES = {
    "convex_opt": {
        "id": "convex_opt",
        "title": "一阶凸优化步长与动量加速对照（GD / Heavy-Ball / Nesterov）",
        "domain": "数值优化 · 机器学习训练动力学",
        "summary": "在不同病态条件数 κ 的强凸二次目标上，定量对照标准梯度下降、Polyak 重球动量与 Nesterov 加速梯度的收敛率与单调性不变量。",
        "keywords": ("优化", "梯度", "步长", "动量", "收敛", "nesterov", "adam", "sgd", "gd", "convex", "条件数"),
        "defaults": {
            "template": "convex_opt",
            "dim": 60,
            "condition_numbers": [10, 50, 200],
            "steps": 80,
            "repeats": 3,
            "data_seed": 20261130,
        },
        "limitations": [
            "仅执行固定强凸二次函数族上的确定性/随机初值一阶迭代，不代表非凸深度网络全局收敛。",
            "步长固定按理论光滑常数 L=κ 与强凸常数 μ=1 设定，未覆盖自适应学习率预热或随机小批量梯度噪声。",
            "有限维合成海森矩阵的 SHA-256 与收敛数值仅用于局部算例核查，不替代一般收敛定理证明。",
        ],
    },
    "lora_rank": {
        "id": "lora_rank",
        "title": "参数高效微调 LoRA 秩预算与抗噪泛化对照（LoRA-r vs. Full-Rank）",
        "domain": "大模型微调 · 低秩表示学习",
        "summary": "在真实低秩增量 ΔW* 叠加有限样本观测噪声的受控设定下，对比不同 LoRA 秩 r 与全量微调的参数压缩比、拟合残差及测试集过拟合曲线。",
        "keywords": ("微调", "lora", "大模型", "参数高效", "泛化", "过拟合", "adapter", "transformer", "秩", "rank"),
        "defaults": {
            "template": "lora_rank",
            "d_model": 64,
            "true_rank": 6,
            "lora_ranks": [2, 6, 12, 24],
            "noise_std_pct": 12,
            "repeats": 3,
            "data_seed": 20261130,
        },
        "limitations": [
            "采用线性教师—学生矩阵增量受控模型刻画低秩适配的偏差—方差权衡，不等同多层非线性 Transformer 端到端微调。",
            "训练噪声为独立同分布高斯扰动；真实指令微调数据还包含分布偏移与标签偏置。",
            "局部合成实验用于验证“秩并非越大泛化越好”的假设边界，不替代真实基准数据集评测。",
        ],
    },
    "nystrom_kernel": {
        "id": "nystrom_kernel",
        "title": "核方法 Nyström 低秩近似与杠杆分采样对照（Uniform vs. Leverage）",
        "domain": "核方法 · 图谱近似 · 科学计算",
        "summary": "在含高相干离群簇的半正定 RBF 核矩阵上，对比均匀地标采样与范数/杠杆权重采样相对于精确谱截断的重构相对误差与核岭回归预测 RMSE。",
        "keywords": ("核", "kernel", "nystrom", "nyström", "采样", "杠杆", "图", "谱", "高斯过程", "近似", "特征"),
        "defaults": {
            "template": "nystrom_kernel",
            "n_samples": 100,
            "landmarks": [10, 20, 40],
            "rbf_gamma_tenths": 5,
            "repeats": 3,
            "data_seed": 20261130,
        },
        "limitations": [
            "仅在有限样本高斯 RBF 核矩阵上评估地标子采样近似，不覆盖任意不定核或超大规模流式核近似。",
            "精确谱分解基线在 n≤180 上直接计算，仅作局部最优下界参照。",
            "实验结果反映有限种子下的采样方差与相干敏感度，不能直接外推至任意真实数据集。",
        ],
    },
}


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _integer(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{name} 必须是 {low} 至 {high} 的整数。")
    return value


def _int_list(sequence, name, min_len, max_len, low, high):
    if not isinstance(sequence, list) or not min_len <= len(sequence) <= max_len:
        raise ValueError(f"{name} 必须包含 {min_len} 至 {max_len} 个不重复整数。")
    for item in sequence:
        _integer(item, name, low, high)
    if len(set(sequence)) != len(sequence):
        raise ValueError(f"{name} 中的参数不能重复。")
    return sorted(sequence)


def list_templates(project=None):
    recommended = recommend_template(project) if isinstance(project, dict) else "convex_opt"
    items = []
    for tid in ("convex_opt", "lora_rank", "nystrom_kernel"):
        spec = TEMPLATES[tid]
        items.append({
            "id": spec["id"],
            "title": spec["title"],
            "domain": spec["domain"],
            "summary": spec["summary"],
            "defaults": copy.deepcopy(spec["defaults"]),
            "limitations": copy.deepcopy(spec["limitations"]),
            "recommended": tid == recommended,
        })
    return {"templates": items, "recommended_template": recommended}


def recommend_template(project):
    if not isinstance(project, dict):
        return "convex_opt"
    dmap = project.get("direction_map") or {}
    form = project.get("intake_form") or {}
    selected_id = dmap.get("selected_topic_id")
    selected = next((t for t in dmap.get("topics", []) if t.get("id") == selected_id), None)
    blob = json.dumps({
        "idea": form.get("initial_idea", dmap.get("initial_idea", "")),
        "context": form.get("context", ""),
        "selected": selected or {},
    }, ensure_ascii=False).lower()
    scores = {tid: sum(1 for kw in spec["keywords"] if kw in blob) for tid, spec in TEMPLATES.items()}
    best = max(scores, key=lambda k: scores[k])
    return best if scores[best] > 0 else "convex_opt"


def validate_config(raw):
    if not isinstance(raw, dict):
        raise ValueError("微实验配置必须是 JSON 对象；不接受代码或路径。")
    tid = raw.get("template", "convex_opt")
    if tid not in TEMPLATES:
        raise ValueError("不支持的微实验模板标识；仅允许 convex_opt、lora_rank 或 nystrom_kernel。")
    allowed = set(TEMPLATES[tid]["defaults"])
    if set(raw) - allowed:
        raise ValueError(f"模板 {tid} 参数存在未授权字段；拒绝执行任意代码、路径或外部参数。")
    cfg = copy.deepcopy(TEMPLATES[tid]["defaults"])
    cfg.update(copy.deepcopy(raw))
    cfg["template"] = tid
    _integer(cfg["repeats"], "repeats", 1, 5)
    _integer(cfg["data_seed"], "data_seed", 0, 2**32 - 1)

    if tid == "convex_opt":
        _integer(cfg["dim"], "dim", 20, 120)
        _integer(cfg["steps"], "steps", 20, 200)
        cfg["condition_numbers"] = _int_list(cfg["condition_numbers"], "condition_numbers", 1, 3, 5, 500)
    elif tid == "lora_rank":
        dim = _integer(cfg["d_model"], "d_model", 32, 128)
        _integer(cfg["true_rank"], "true_rank", 2, min(16, dim // 2))
        cfg["lora_ranks"] = _int_list(cfg["lora_ranks"], "lora_ranks", 1, 4, 1, min(32, dim - 2))
        _integer(cfg["noise_std_pct"], "noise_std_pct", 1, 30)
    elif tid == "nystrom_kernel":
        n_samples = _integer(cfg["n_samples"], "n_samples", 60, 180)
        cfg["landmarks"] = _int_list(cfg["landmarks"], "landmarks", 1, 3, 6, min(60, n_samples - 10))
        _integer(cfg["rbf_gamma_tenths"], "rbf_gamma_tenths", 1, 20)
    return cfg


def _selected(project):
    record = project.get("direction_map", {})
    selected_id = record.get("selected_topic_id")
    if record.get("stage") != "topic_selected" or not selected_id:
        return None
    return next((topic for topic in record.get("topics", []) if topic.get("id") == selected_id), None)


def _topic_hash(topic):
    return hashlib.sha256(json.dumps(topic, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def _worker_environment():
    environment = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if any(part in upper for part in ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")):
            continue
        if upper.startswith(("QWEN_", "DASHSCOPE_", "DEEPSEEK_", "OPENAI_", "YANZHENG_MODEL_", "PYTHON")):
            continue
        environment[key] = value
    environment.update(_THREAD_ENV)
    environment["PYTHONIOENCODING"] = "utf-8"
    return environment


def _finite(value):
    if isinstance(value, dict):
        return all(_finite(item) for item in value.values())
    if isinstance(value, list):
        return all(_finite(item) for item in value)
    return not isinstance(value, float) or math.isfinite(value)


def _failure(record, code, message, *, unknown=False):
    record["status"] = "failed"
    record["finished_at"] = _now()
    record["error"] = {"code": code, "message": message}
    record["checks"]["passed"] = False
    record["provenance"]["execution_state"] = "unknown" if unknown else "confirmed_not_started"
    record["execution_state_unknown"] = unknown
    return record


def run(project, raw_config):
    topic = _selected(project)
    if topic is None:
        raise ValueError("请先在「方向探索」中明确选定一个候选研究方向，再运行受控数值微实验。")
    config = validate_config(raw_config)
    tid = config["template"]
    spec = TEMPLATES[tid]
    topic_copy = copy.deepcopy(topic)
    stamp = _now()
    record = {
        "schema_version": "1.0",
        "record_type": "research_experiment_run",
        "id": uuid.uuid4().hex,
        "experiment_type": tid,
        "template_title": spec["title"],
        "version": SUITE_VERSION,
        "status": "failed",
        "created_at": stamp,
        "started_at": None,
        "finished_at": None,
        "config": config,
        "selected_topic_id": topic_copy["id"],
        "selected_topic_snapshot": topic_copy,
        "selected_topic_sha256": _topic_hash(topic_copy),
        "provenance": {
            "new_experiments_executed": False,
            "execution_state": "confirmed_not_started",
            "code_source": "fixed_declarative_micro_worker",
            "external_model_api_called": False,
        },
        "metrics": {"dataset_count": 0, "configuration_count": 0, "total_run_count": 0},
        "checks": {"passed": False},
        "datasets": [],
        "rows": [],
        "groups": [],
        "limitations": copy.deepcopy(spec["limitations"]),
        "environment": {},
        "definitions": {},
    }
    if not _RUN_LOCK.acquire(blocking=False):
        return _failure(record, "busy", "另一个微实验正在运行；本次未启动，请稍后重试。")
    try:
        record["started_at"] = _now()
        completed = subprocess.run(
            [sys.executable, "-I", "-B", str(WORKER)],
            input=json.dumps(config).encode("utf-8"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(BASE),
            env=_worker_environment(),
            shell=False,
            timeout=MAX_RUNTIME_SECONDS,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if len(completed.stdout) > MAX_OUTPUT_BYTES or len(completed.stderr) > MAX_OUTPUT_BYTES:
            return _failure(record, "output_limit", "微实验输出超过上限；保留失败记录。", unknown=True)
        if completed.returncode != 0:
            return _failure(record, "worker_failed", "微实验隔离进程未正常退出；未采信部分输出。", unknown=True)
        try:
            payload = json.loads(completed.stdout.decode("utf-8"))
            req = {"status", "execution_started", "metrics", "checks", "datasets", "rows", "groups", "environment", "definitions"}
            if not isinstance(payload, dict) or not req.issubset(payload) or not _finite(payload):
                raise ValueError()
            if payload["status"] == "success" and (payload["checks"].get("passed") is not True or payload["execution_started"] is not True):
                raise ValueError()
        except (ValueError, TypeError, KeyError, UnicodeDecodeError):
            return _failure(record, "invalid_result", "微实验输出未通过结构与数值有限性核查。", unknown=True)
        for key in ("status", "metrics", "checks", "datasets", "rows", "groups", "environment", "definitions"):
            record[key] = payload[key]
        executed = bool(payload["execution_started"])
        record["provenance"].update({
            "new_experiments_executed": executed,
            "execution_state": "confirmed_started" if executed else "confirmed_not_started",
            "worker_sha256": hashlib.sha256(WORKER.read_bytes()).hexdigest(),
        })
        record["finished_at"] = _now()
        if payload["status"] == "failed":
            record["error"] = payload.get("error") or {"code": "computation_failed", "message": "微实验数值检查未通过。"}
        return record
    except subprocess.TimeoutExpired:
        return _failure(record, "timeout", "微实验超过 20 秒已终止；未将部分输出计为成功。", unknown=True)
    except OSError:
        return _failure(record, "start_failed", "无法启动隔离微实验进程。")
    finally:
        _RUN_LOCK.release()


def attach_result(project, record):
    import engine
    if any(prev.get("id") == record["id"] for prev in project.get("experiments", [])):
        raise ValueError("该实验记录已经保存。")
    saved = copy.deepcopy(record)
    topic = _selected(project)
    saved["attachment"] = {
        "selected_topic_matches_current": bool(
            topic and topic.get("id") == saved["selected_topic_id"] and _topic_hash(topic) == saved["selected_topic_sha256"]
        )
    }
    project.setdefault("experiments", []).append(saved)
    metrics = saved.get("metrics", {})
    title = saved.get("template_title") or saved.get("experiment_type")
    summary = (
        f"声明式微实验「{title}」完成：{metrics.get('dataset_count', 0)} 组受控对象、"
        f"{metrics.get('total_run_count', 0)} 次运行，全部不变量检查通过。"
        if saved["status"] == "success"
        else f"声明式微实验「{title}」失败：" + saved.get("error", {}).get("message", "未取得有效结果。")
    )
    engine.add_event(project, "experiment_completed" if saved["status"] == "success" else "experiment_failed", summary)


def export_csv(record):
    buffer = io.StringIO(newline="")
    rows = record.get("rows", [])
    extra_keys = []
    for row in rows:
        for k in row:
            if k not in extra_keys:
                extra_keys.append(k)
    fields = ["experiment_id", "experiment_type"] + extra_keys
    restored = record.get("backup_restore")
    if restored:
        fields.extend(["record_origin", "restored_at", "revalidated_on_this_machine"])
    writer = csv.DictWriter(buffer, fieldnames=fields, lineterminator="\n")
    writer.writeheader()
    for row in rows:
        item = {k: row.get(k, "") for k in fields}
        item["experiment_id"] = record["id"]
        item["experiment_type"] = record.get("experiment_type", "")
        if restored:
            item.update(
                record_origin="external_backup_snapshot",
                restored_at=restored.get("restored_at", ""),
                revalidated_on_this_machine=False,
            )
        writer.writerow(item)
    return buffer.getvalue()
