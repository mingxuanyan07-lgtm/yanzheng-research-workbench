"""Read-only competition exhibits. Every artifact is addressed by a fixed name."""
import csv
import hashlib
import io
import json
import math
from pathlib import Path
from statistics import median

import benchmark_sources as sources

DATA = Path(__file__).with_name("competition_data")
CASES = {
    "a": {"task": "task_a_rsvd", "paper": "Halko、Martinsson 与 Tropp",
          "request_id": "0238cd80-ea3a-922f-9dad-3fc42bfbdff4",
          "response_sha256": "89b3698a149bf6fe208deadc1ec0a2a53247e0012a6fd927586b818d99d9e11c",
          "verdict": "退回 0.01 的验收阈值，采用同一矩阵的最优秩 k 残差作为基线。",
          "reason": "在约定的平台谱上有 25 个奇异值等于 1。目标秩为 10 或 20 时，最佳相对谱残差仍是 1，任何秩 k 实现都达不到 0.01。",
          "scope": "论文给出正交化的动机与步骤。90 组对照和计时取自本机合成矩阵实验。"},
    "b": {"task": "task_b_pca", "paper": "Cameron Musco 与 Christopher Musco",
          "request_id": "4958219b-21e4-93e6-ad48-39dbb75c28f6",
          "response_sha256": "f3e522fd3d379e2d2614adcedf89d0cf5eab6eda62a2d9a5de9ddf5426d679c2",
          "verdict": "停止仅凭重构残差验收 PCA，同时检查每个分量捕获的方差。",
          "reason": "降序正奇异值之比 σ₂/σ₃ 至少为 1。模型写的成功条件无法达到。独立的小矩阵还给出了谱残差最优、方向却只保留 1/9 方差的情形。",
          "scope": "论文图 1 使用真实图数据。下方是另行构造的中心化反例，用于检验指标。"},
}
FAMILIES = ("exponential", "slow_decay", "plateau_tail")
METHODS = ("each_step", "final_only")
REVIEW_SHA = "6e52ce4f19f2ae8ebb5225f1ca611be04516551c296523c0eb992e70c07fc2dc"
REPLAY_SHA = "ac9333d87a0e22499574ae187aa19cee483ff9a4f581c0819a32c65d1b531710"
LEAN_FILES = {"controls": ("lean-controls.json", "7fc7eb74dc1aa464496b47937898621f43241f5556f573dde4b5ffe5e8bebd7c"),
              "fresh-cache": ("lean-fresh-cache.json", "b77af00d1f972994ae7c35c32f5e3e8827fc9a5c9202464b8f2ae7ce1e531fe1")}


def _read(name):
    try:
        return (DATA / name).read_bytes()
    except OSError as exc:
        raise sources.SourceUnavailable("展示所需的公开记录暂时不可用，请检查本地运行包。") from exc


def artifact(case, kind):
    spec = CASES[case]
    if kind == "review":
        raw = _read("codex-case-review.md")
        if hashlib.sha256(raw).hexdigest() != REVIEW_SHA:
            raise sources.SourceUnavailable("Codex 审阅存档的指纹不一致。")
        return raw, "text/markdown", "codex-case-review-20261120.md"
    if kind == "paper":
        return sources.paper_bytes(spec["task"]), "application/pdf", sources.TASK_PAPERS[spec["task"]] + ".pdf"
    if kind == "response":
        raw = _read(f"response-{case}.json")
        if hashlib.sha256(raw).hexdigest() == spec["response_sha256"]:
            return raw, "application/json", f"qwen-{case}-response.json"
        raise sources.SourceUnavailable("模型返回文本的指纹失配，请检查记录。")
    if case == "a" and kind in ("results", "run"):
        run = _read("run.json")
        rows = _read("results.csv")
        if hashlib.sha256(rows).hexdigest() != json.loads(run)["results_sha256"]:
            raise sources.SourceUnavailable("实验明细与运行记录的指纹不一致。")
        return (rows, "text/csv", "paired-qr.csv") if kind == "results" else (run, "application/json", "paired-qr-run.json")
    raise KeyError(kind)


def paired_results():
    raw, _, _ = artifact("a", "results")
    run = json.loads(_read("run.json"))
    pairs = {}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        key = row["family"], int(row["k"]), int(row["q"]), int(row["seed"])
        methods = pairs.setdefault(key, {})
        method = row["qr_strategy"]
        if method in methods or method not in METHODS:
            raise ValueError("重复或未知的配对实验策略。")
        values = [float(row[field]) for field in ("spectral_ratio", "algorithm_ms_median")]
        if not all(math.isfinite(x) and x > 0 for x in values):
            raise ValueError("实验指标无效。")
        if (row["m"], row["n"], row["p"], int(row["block_matrix_products"])) != ("512", "384", "10", 2 * key[2] + 2):
            raise ValueError("实验预算或矩阵规格与协议不一致。")
        methods[method] = (*values, row["matrix_sha256"], int(row["repeats"]))

    cells, deltas = [], []
    for family in FAMILIES:
        for k in (10, 20):
            for q in (0, 1, 2):
                cell = {"family": family, "rank": k, "q": q, "block_products": 2 * q + 2}
                batch = [pairs[family, k, q, seed] for seed in range(5)]
                for pair in batch:
                    left, right = (pair[method] for method in METHODS)
                    if left[2:] != right[2:] or left[3] != 3:
                        raise ValueError("对照两臂使用的矩阵或重复次数不一致。")
                    deltas.append(abs(left[0] - right[0]))
                for method in METHODS:
                    cell[method] = {"spectral_ratio": median(p[method][0] for p in batch),
                                    "algorithm_ms": median(p[method][1] for p in batch)}
                cells.append(cell)
    executions = sum(record[3] for pair in pairs.values() for record in pair.values())
    if not (len(pairs) == run["configuration_count"] == len(deltas)
            and run["paired_qr"] is True and run["rows"] == 2 * len(pairs)
            and run["algorithm_runs"] == executions):
        raise ValueError("配对实验的运行清单与明细不一致。")
    return {"cells": cells, "pairs": len(pairs), "runs": executions,
            "maximum_spectral_ratio_difference": max(deltas), "run_at": run["run_at"]}


def exhibit(case):
    spec = CASES[case]
    task = spec["task"]
    raw, _, _ = artifact(case, "response")
    artifact(case, "review")
    topics = json.loads(raw)["topics"]
    claim = topics[0]["first_validation"]["baseline"] if case == "a" else topics[1]["first_validation"]["success_signal"]
    doc, excerpts = sources.paper_evidence(task, sources.paper_bytes(task), "public-exhibit", "S001")
    result = {**spec, "case": case, "model": "qwen-plus", "reviewer": "Codex", "review_origin": "archived",
              "model_claim": claim, "review_archive_date": "2026-11-20", "review_sha256": REVIEW_SHA,
              "paper_version": sources.TASK_PAPERS[task], "paper_sha256": doc["file_sha256"],
              "excerpts": [{"label": e["label"], **{k: v for k, v in e["anchor"].items() if k != "document_id"}}
                           for e in excerpts]}
    if case == "a":
        result["experiment"] = paired_results()
    return result


def lean_artifact(kind):
    name, expected = LEAN_FILES[kind]
    raw = _read(name)
    if hashlib.sha256(raw).hexdigest() != expected:
        raise sources.SourceUnavailable("Lean 对照记录的指纹不一致。")
    return raw


def lean_summary():
    run = json.loads(lean_artifact("controls"))
    cache = json.loads(lean_artifact("fresh-cache"))
    rows = run["controls"]
    matched = sum(r["status"] == r["expected"] and r["audited"] == (r["expected"] in ("passed", "refuted")) for r in rows)
    return {"matched": matched, "total": len(rows), "toolchain": run["toolchain"],
            "negations": sum(r.get("checked_polarity") == "negation" and r["status"] == "refuted" and r["audited"] for r in rows),
            "cache": cache, "run_at": run["run_at"]}


def gate_replay():
    raw = _read("gate-replay.json")
    if hashlib.sha256(raw).hexdigest() != REPLAY_SHA:
        raise sources.SourceUnavailable("逐次结构校验的回放记录指纹不一致。")
    return raw


def recorded_metrics():
    """Compute figures from archived calls and a dated controls run. No new Lean/model call."""
    metrics = {}
    calls_file = sources.PAPER_DIR.parent / "model-calls.json"
    try:
        calls = json.loads(calls_file.read_bytes())
        metrics["historical"] = {"total": len(calls), "contract_passed": sum(
            c["status"] == "success" and c.get("application_status") in ("applied", "rejected_by_user", "pending_review")
            for c in calls)}
    except (OSError, KeyError, ValueError, TypeError):
        metrics["historical"] = None
    try:
        replay = json.loads(gate_replay())
        metrics["replay"] = {"total": len(replay["calls"]), "passed": sum(
            row["with_normalization"]["accepted"] for row in replay["calls"])}
    except (KeyError, ValueError, TypeError):
        metrics["replay"] = None
    try:
        log = json.loads(lean_artifact("controls"))
        legal = [r for r in log["controls"] if r["kind"] == "valid_proof"]
        good = [r for r in legal if r["status"] == "passed" and r["audited"]]
        metrics["lean"] = {"total": len(legal), "passed": len(good), "run_at": log["run_at"],
                           "scope": log["cache_scope"], "median_ms": median(r["duration_ms"] for r in good) if good else None}
    except (KeyError, ValueError, TypeError):
        metrics["lean"] = None
    return metrics
