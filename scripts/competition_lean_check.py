"""Run the registered competition controls and save measured timings and proof identities."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "webapp"))
import lean_service
import lean_sketch_service as sketches
import lean_worker


def run():
    warm = lean_service.warmup()
    if not warm.get("available"):
        return {"warmup": warm, "controls": [], "ok": False}
    rows = []
    for case in lean_worker.load_cases().values():
        timeout = 0.30 if case["fixture_kind"] == "timeout" else 10.0
        result = lean_service.run({"case_id": case["case_id"]}, timeout_seconds=timeout)
        execution = result["execution"]
        rows.append({"case": case["case_id"], "kind": case["fixture_kind"], "expected": case["expected_status"],
                     "status": result["status"], "error_code": (result.get("error") or {}).get("code"),
                     "source_sha256": result["source"]["sha256"], "statement": result["formal_statement"]["source"],
                     "elaborated_sha256": result["formal_statement"]["elaborated_sha256"],
                     "audited": result["trust"]["passed"], "duration_ms": result["duration_ms"],
                     "import_ms": execution.get("preparation_duration_ms"), "case_ms": execution.get("case_duration_ms")})
    negative_parameters = {"pass_budget_compare": {"q_high": 0}, "grid_cardinality_check": {"claimed_total": 80},
                           "error_budget_split": {"target_tol_bps": 199}, "lora_param_compression": {"lora_r": 32}}
    for template, changed in negative_parameters.items():
        for parameters, expected in (({}, "passed"), (changed, "refuted")):
            record = sketches.verify_sketch({"template": template, **parameters})
            rows.append({"case": template, "kind": "parameterized", "parameters": record["parameters"],
                         "statement": record["statement"], "checked_polarity": record["checked_polarity"],
                         "synthesized_sha256": record["synthesized_sha256"], "expected": expected,
                         "status": record["status"], "error_code": record.get("error_code"),
                         "audited": record["trust"]["passed"], "duration_ms": record["duration_ms"]})
    ok = all(r["status"] == r["expected"] and (r["audited"] == (r["expected"] in ("passed", "refuted")))
             for r in rows)
    return {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "toolchain": lean_worker.TOOLCHAIN,
            "cache_scope": "同一台 Windows 机器，先预热；操作系统启动时的冷缓存未单独控制。",
            "warmup": warm, "controls": rows, "ok": ok}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    results = run()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(results, file, indent=2, ensure_ascii=False)
        file.write("\n")
    print(f"{len(results['controls'])} controls, all expected outcomes: {results['ok']}")
    raise SystemExit(0 if results["ok"] else 1)
