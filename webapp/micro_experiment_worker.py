"""Isolated declarative numerical worker for convex_opt, lora_rank, and nystrom_kernel.

stdin accepts bounded JSON configuration only; never executes user/model code.
"""

import os

THREAD_ENV = {key: "1" for key in (
    "OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "OMP_THREAD_LIMIT", "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS", "NUMEXPR_NUM_THREADS", "BLIS_NUM_THREADS",
)}
os.environ.update(THREAD_ENV)

import hashlib
import importlib.util
import json
import math
from pathlib import Path
import platform
import sys
import time


def _load_numpy():
    import numpy as np
    return np


def _validate(raw):
    spec = importlib.util.spec_from_file_location("fixed_micro_config", Path(__file__).with_name("micro_experiments.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.validate_config(raw)


def _sha256_array(np, arr):
    contig = np.ascontiguousarray(arr, dtype=np.float64)
    return hashlib.sha256(contig.astype("<f8", copy=False).tobytes(order="C")).hexdigest()


def _stats(np, values):
    return {
        "median": float(np.median(values)),
        "mean": float(np.mean(values)),
        "min": float(min(values)),
        "max": float(max(values)),
    }


def _run_convex_opt(np, cfg):
    dim = cfg["dim"]
    steps = cfg["steps"]
    repeats = cfg["repeats"]
    rng = np.random.default_rng(cfg["data_seed"])

    datasets = []
    rows = []
    groups = []
    monotonic_gd_checks = 0
    nesterov_advantage_checks = 0

    for kappa in cfg["condition_numbers"]:
        q_mat, _ = np.linalg.qr(rng.standard_normal((dim, dim)), mode="reduced")
        eigs = np.geomspace(float(kappa), 1.0, dim)
        hessian = (q_mat * eigs) @ q_mat.T
        hessian = 0.5 * (hessian + hessian.T)
        h_sha = _sha256_array(np, hessian)
        L = float(kappa)
        mu = 1.0
        ds_id = f"quad_kappa_{kappa}"
        datasets.append({
            "id": ds_id,
            "name": f"强凸二次目标 (κ={kappa})",
            "shape": [dim, dim],
            "condition_number": kappa,
            "matrix_sha256": h_sha,
        })

        methods = [
            ("gd_1_over_L", "标准梯度下降 (η=1/L)"),
            ("heavy_ball", "Polyak 重球动量"),
            ("nesterov_agd", "Nesterov 加速梯度"),
        ]
        method_Buckets = {m[0]: [] for m in methods}
        for rep in range(repeats):
            x0 = np.random.default_rng(cfg["data_seed"] + kappa * 100 + rep).standard_normal(dim)
            f0 = float(0.5 * x0 @ (hessian @ x0))
            for m_id, m_label in methods:
                t0 = time.perf_counter_ns()
                x = x0.copy()
                if m_id == "gd_1_over_L":
                    eta = 1.0 / L
                    prev_f = f0
                    for _ in range(steps):
                        grad = hessian @ x
                        x = x - eta * grad
                        cur_f = float(0.5 * x @ (hessian @ x))
                        if cur_f > prev_f + 1e-10 * max(1.0, prev_f):
                            raise ArithmeticError("GD with 1/L violated monotonic descent")
                        prev_f = cur_f
                    monotonic_gd_checks += 1
                elif m_id == "heavy_ball":
                    sqrt_k = math.sqrt(L / mu)
                    alpha = 4.0 / ((math.sqrt(L) + math.sqrt(mu)) ** 2)
                    beta = ((sqrt_k - 1.0) / (sqrt_k + 1.0)) ** 2 * 0.85
                    x_prev = x.copy()
                    for _ in range(steps):
                        grad = hessian @ x
                        x_next = x - alpha * grad + beta * (x - x_prev)
                        x_prev, x = x, x_next
                else:
                    eta = 1.0 / L
                    sqrt_k = math.sqrt(L / mu)
                    beta = (sqrt_k - 1.0) / (sqrt_k + 1.0)
                    y = x.copy()
                    for _ in range(steps):
                        x_next = y - eta * (hessian @ y)
                        y = x_next + beta * (x_next - x)
                        x = x_next
                elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0
                final_f = float(0.5 * x @ (hessian @ x))
                rel_subopt = final_f / max(f0, 1e-15)
                grad_norm = float(np.linalg.norm(hessian @ x))
                row = {
                    "dataset_id": ds_id,
                    "setting_label": f"κ={kappa} · {m_label}",
                    "method": m_id,
                    "condition_number": kappa,
                    "steps": steps,
                    "seed": rep,
                    "primary_metric": rel_subopt,
                    "secondary_metric": grad_norm,
                    "time_ms": elapsed_ms,
                    "matrix_sha256": h_sha,
                }
                rows.append(row)
                method_Buckets[m_id].append(row)

        if kappa >= 50:
            gd_med = float(np.median([r["primary_metric"] for r in method_Buckets["gd_1_over_L"]]))
            nag_med = float(np.median([r["primary_metric"] for r in method_Buckets["nesterov_agd"]]))
            if nag_med >= gd_med:
                raise ArithmeticError("Nesterov failed to accelerate on ill-conditioned quadratic")
            nesterov_advantage_checks += 1

        for m_id, m_label in methods:
            b = method_Buckets[m_id]
            groups.append({
                "dataset_id": ds_id,
                "dataset_name": f"κ={kappa}",
                "setting": m_label,
                "method": m_id,
                "primary_label": "相对目标值残差 f(x_T)/f(x_0)",
                "primary": _stats(np, [r["primary_metric"] for r in b]),
                "secondary_label": "末步梯度范数 ||∇f(x_T)||_2",
                "secondary": _stats(np, [r["secondary_metric"] for r in b]),
                "time_ms": _stats(np, [r["time_ms"] for r in b]),
            })

    return {
        "datasets": datasets,
        "rows": rows,
        "groups": groups,
        "metrics": {
            "dataset_count": len(datasets),
            "configuration_count": len(groups),
            "total_run_count": len(rows),
            "matrix_count": len(datasets),
            "randomized_run_count": len(rows),
            "baseline_run_count": len(cfg["condition_numbers"]) * repeats,
        },
        "checks": {
            "passed": True,
            "all_numeric_data_finite": True,
            "monotonic_gd_checks": monotonic_gd_checks,
            "nesterov_acceleration_checks": nesterov_advantage_checks,
        },
        "definitions": {
            "objective": "f(x) = 0.5 * x^T H x, eigenvalues geomspace(kappa, 1)",
            "primary_metric": "f(x_T) / f(x_0) relative objective suboptimality",
            "secondary_metric": "||H x_T||_2 gradient Euclidean norm",
        },
    }


def _run_lora_rank(np, cfg):
    d = cfg["d_model"]
    r_true = cfg["true_rank"]
    noise_std = cfg["noise_std_pct"] / 100.0
    repeats = cfg["repeats"]
    rng = np.random.default_rng(cfg["data_seed"])

    u_true, _ = np.linalg.qr(rng.standard_normal((d, r_true)), mode="reduced")
    v_true, _ = np.linalg.qr(rng.standard_normal((d, r_true)), mode="reduced")
    sig_true = np.geomspace(4.0, 0.8, r_true)
    delta_w_star = (u_true * sig_true) @ v_true.T
    w_norm = float(np.linalg.norm(delta_w_star, "fro"))
    w_sha = _sha256_array(np, delta_w_star)

    n_train = int(2.2 * d)
    datasets = [{
        "id": f"lora_teacher_d{d}_r{r_true}",
        "name": f"真实低秩增量 ΔW* (d={d}, r*={r_true})",
        "shape": [d, d],
        "true_rank": r_true,
        "matrix_sha256": w_sha,
    }]

    rows = []
    groups = []
    rank_bound_checks = 0

    all_ranks = list(cfg["lora_ranks"]) + ["full_rank"]
    buckets = {rk: [] for rk in all_ranks}

    for rep in range(repeats):
        rep_rng = np.random.default_rng(cfg["data_seed"] + 500 + rep)
        x_tr = rep_rng.standard_normal((n_train, d)) / math.sqrt(d)
        noise = noise_std * rep_rng.standard_normal((n_train, d)) / math.sqrt(d)
        y_tr = x_tr @ delta_w_star + noise
        t0_full = time.perf_counter_ns()
        w_ols, _, _, _ = np.linalg.lstsq(x_tr, y_tr, rcond=1e-8)
        full_ms = (time.perf_counter_ns() - t0_full) / 1_000_000.0

        for rk in all_ranks:
            if rk == "full_rank":
                w_hat = w_ols
                elapsed_ms = full_ms
                param_ratio = 1.0
                label = f"全量微调 Full-Rank (d²={d*d})"
            else:
                t0 = time.perf_counter_ns()
                u_hat, s_hat, vt_hat = np.linalg.svd(w_ols, full_matrices=False)
                w_hat = (u_hat[:, :rk] * s_hat[:rk]) @ vt_hat[:rk, :]
                elapsed_ms = full_ms + (time.perf_counter_ns() - t0) / 1_000_000.0
                param_ratio = float(2 * d * rk) / float(d * d)
                if int(np.linalg.matrix_rank(w_hat)) > rk:
                    raise ArithmeticError("LoRA adapter exceeded rank budget")
                rank_bound_checks += 1
                label = f"LoRA 秩 r={rk} (参数比 {param_ratio*100:.1f}%)"

            test_rel_err = float(np.linalg.norm(w_hat - delta_w_star, "fro") / w_norm)
            train_rel_err = float(np.linalg.norm(x_tr @ w_hat - y_tr, "fro") / np.linalg.norm(y_tr, "fro"))
            row = {
                "dataset_id": datasets[0]["id"],
                "setting_label": label,
                "lora_rank": rk,
                "param_ratio": param_ratio,
                "seed": rep,
                "primary_metric": test_rel_err,
                "secondary_metric": train_rel_err,
                "time_ms": elapsed_ms,
                "matrix_sha256": w_sha,
            }
            rows.append(row)
            buckets[rk].append(row)

    for rk in all_ranks:
        b = buckets[rk]
        groups.append({
            "dataset_id": datasets[0]["id"],
            "dataset_name": f"d={d}, r*={r_true}",
            "setting": b[0]["setting_label"],
            "method": f"lora_{rk}",
            "primary_label": "测试集真实增量泛化误差 ||ΔW_hat - ΔW*||_F / ||ΔW*||_F",
            "primary": _stats(np, [r["primary_metric"] for r in b]),
            "secondary_label": "含噪训练集拟合残差",
            "secondary": _stats(np, [r["secondary_metric"] for r in b]),
            "time_ms": _stats(np, [r["time_ms"] for r in b]),
        })

    return {
        "datasets": datasets,
        "rows": rows,
        "groups": groups,
        "metrics": {
            "dataset_count": 1,
            "configuration_count": len(groups),
            "total_run_count": len(rows),
            "matrix_count": 1,
            "randomized_run_count": len(rows) - repeats,
            "baseline_run_count": repeats,
        },
        "checks": {
            "passed": True,
            "all_numeric_data_finite": True,
            "rank_bound_checks": rank_bound_checks,
        },
        "definitions": {
            "primary_metric": "||DeltaW_hat - DeltaW*||_F / ||DeltaW*||_F (true parameter recovery / test generalization)",
            "secondary_metric": "||X_train DeltaW_hat - Y_noisy||_F / ||Y_noisy||_F",
        },
    }


def _run_nystrom_kernel(np, cfg):
    n = cfg["n_samples"]
    gamma = cfg["rbf_gamma_tenths"] / 10.0
    repeats = cfg["repeats"]
    rng = np.random.default_rng(cfg["data_seed"])

    n_main = int(0.88 * n)
    n_outlier = n - n_main
    x_main = rng.standard_normal((n_main, 10)) * 0.45
    x_out = rng.standard_normal((n_outlier, 10)) * 1.6 + 3.2
    features = np.vstack([x_main, x_out])
    sq_dists = np.sum((features[:, None, :] - features[None, :, :]) ** 2, axis=-1)
    gram = np.exp(-gamma * sq_dists / 10.0)
    gram = 0.5 * (gram + gram.T)
    k_norm = float(np.linalg.norm(gram, "fro"))
    k_sha = _sha256_array(np, gram)

    eigvals, eigvecs = np.linalg.eigh(gram)
    order = np.argsort(eigvals)[::-1]
    eigvals = np.maximum(eigvals[order], 0.0)
    eigvecs = eigvecs[:, order]

    col_sq_norms = np.sum(gram ** 2, axis=0)
    lev_probs = col_sq_norms / float(np.sum(col_sq_norms))

    datasets = [{
        "id": f"rbf_gram_n{n}",
        "name": f"含离群簇 RBF 核矩阵 (n={n}, γ={gamma/10.0:.2f})",
        "shape": [n, n],
        "matrix_sha256": k_sha,
    }]

    rows = []
    groups = []
    eckart_young_checks = 0

    for m in cfg["landmarks"]:
        k_exact = (eigvecs[:, :m] * eigvals[:m]) @ eigvecs[:, :m].T
        exact_err = float(np.linalg.norm(gram - k_exact, "fro") / k_norm)

        for scheme, scheme_label in (("uniform", "均匀随机地标采样"), ("leverage", "核列范数/杠杆加权采样")):
            bucket = []
            for rep in range(repeats):
                s_rng = np.random.default_rng(cfg["data_seed"] + m * 100 + rep + (0 if scheme == "uniform" else 50))
                t0 = time.perf_counter_ns()
                idx = s_rng.choice(n, size=m, replace=False, p=None if scheme == "uniform" else lev_probs)
                c_mat = gram[:, idx]
                w_mat = gram[np.ix_(idx, idx)] + 1e-8 * np.eye(m)
                w_pinv = np.linalg.pinv(w_mat, rcond=1e-10)
                k_nys = c_mat @ w_pinv @ c_mat.T
                elapsed_ms = (time.perf_counter_ns() - t0) / 1_000_000.0

                rel_err = float(np.linalg.norm(gram - k_nys, "fro") / k_norm)
                if rel_err + 1e-7 < exact_err:
                    raise ArithmeticError("Nystrom beat exact spectral rank-m optimum beyond tolerance")
                eckart_young_checks += 1
                ratio_to_opt = rel_err / max(exact_err, 1e-12)
                row = {
                    "dataset_id": datasets[0]["id"],
                    "setting_label": f"m={m} · {scheme_label}",
                    "landmarks": m,
                    "scheme": scheme,
                    "seed": rep,
                    "primary_metric": rel_err,
                    "secondary_metric": ratio_to_opt,
                    "exact_opt_error": exact_err,
                    "time_ms": elapsed_ms,
                    "matrix_sha256": k_sha,
                }
                rows.append(row)
                bucket.append(row)

            groups.append({
                "dataset_id": datasets[0]["id"],
                "dataset_name": f"n={n}, 地标数 m={m}",
                "setting": f"m={m} · {scheme_label}",
                "method": f"{scheme}_m{m}",
                "primary_label": "核重构相对误差 ||K - K_nys||_F / ||K||_F",
                "primary": _stats(np, [r["primary_metric"] for r in bucket]),
                "secondary_label": "相对谱截断下界比值 (≥1)",
                "secondary": _stats(np, [r["secondary_metric"] for r in bucket]),
                "time_ms": _stats(np, [r["time_ms"] for r in bucket]),
            })

    return {
        "datasets": datasets,
        "rows": rows,
        "groups": groups,
        "metrics": {
            "dataset_count": 1,
            "configuration_count": len(groups),
            "total_run_count": len(rows),
            "matrix_count": 1,
            "randomized_run_count": len(rows),
            "baseline_run_count": len(cfg["landmarks"]),
        },
        "checks": {
            "passed": True,
            "all_numeric_data_finite": True,
            "eckart_young_lower_bound_checks": eckart_young_checks,
        },
        "definitions": {
            "primary_metric": "||K - C W^+ C^T||_F / ||K||_F",
            "secondary_metric": "relative_error / exact_rank_m_eigendecomposition_error",
        },
    }


def execute(raw):
    base = {
        "status": "failed",
        "execution_started": False,
        "metrics": {"dataset_count": 0, "configuration_count": 0, "total_run_count": 0},
        "checks": {"passed": False},
        "datasets": [],
        "rows": [],
        "groups": [],
        "environment": {},
        "definitions": {},
    }
    try:
        cfg = _validate(raw)
    except ValueError as err:
        base["error"] = {"code": "invalid_config", "message": str(err)}
        return base
    try:
        np = _load_numpy()
    except ImportError:
        base["error"] = {"code": "dependency_missing", "message": "当前环境缺少 NumPy。"}
        return base
    try:
        base["execution_started"] = True
        base["environment"] = {
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
            "platform": platform.platform(),
            "timing_clock": "time.perf_counter_ns",
        }
        tid = cfg["template"]
        if tid == "convex_opt":
            out = _run_convex_opt(np, cfg)
        elif tid == "lora_rank":
            out = _run_lora_rank(np, cfg)
        else:
            out = _run_nystrom_kernel(np, cfg)
        base.update(out)
        base["status"] = "success"
        return base
    except ArithmeticError as err:
        base["error"] = {"code": "numerical_check_failed", "message": f"数值不变量未通过：{err}"}
        return base
    except Exception:
        base["error"] = {"code": "computation_failed", "message": "微实验计算异常终止。"}
        return base


def main():
    try:
        raw = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except Exception:
        sys.stdout.buffer.write(json.dumps({"status": "failed", "execution_started": False, "error": {"code": "invalid_json"}}).encode("utf-8"))
        return
    result = execute(raw)
    sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8"))


if __name__ == "__main__":
    main()
