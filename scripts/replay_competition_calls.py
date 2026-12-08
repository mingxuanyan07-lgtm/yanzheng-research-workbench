"""Replay the nine public, archived responses against the evidence each request saw."""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "webapp"))
import verification_pipeline
import workflow

ARCHIVE = ROOT / "output/public-cases/20261023"


def read(path):
    return json.loads(path.read_bytes())


def reconstruct(archived, context):
    project = workflow.initialize_project(archived["intake_form"])
    if project["direction_map"]["initial_idea"] != context["initial_idea"]:
        raise ValueError("归档提问与项目不匹配")
    sources = {(s["run_id"], s["source_id"]): s for s in context["sources"]}
    project["literature_searches"] = []
    for old in archived["literature_searches"]:
        entries = []
        for raw in old["sources"]:
            seen = sources.get((old["id"], raw["id"]))
            if seen:
                entries.append({**raw, "title":seen["title"], "url":seen["url"], "versions":seen.get("versions", []),
                                "verification":seen["retrieval_verification"], "checked_at":seen["retrieval_checked_at"]})
        if entries:
            project["literature_searches"].append({"id": old["id"], "sources": entries})
    by_id = {n["id"]:n for n in archived["reading_notes"]}
    docs = set()
    project["reading_notes"] = []
    for note in context["reading_notes"]:
        saved = by_id[note["id"]]
        if any(saved.get(k) != v for k,v in note.items() if k in saved):
            raise ValueError("当时的笔记与留档快照不匹配")
        project["reading_notes"].append(copy.deepcopy(saved))
        if note.get("document_anchor"):
            docs.add(note["document_anchor"]["document_id"])
    project["paper_documents"] = [d for d in archived["paper_documents"] if d["id"] in docs]
    actual = workflow.context_sources(project)
    fields = ("id","title","url","versions","verification","run_id","source_id","user_confirmed_reading")
    if [[s.get(f) for f in fields] for s in actual] != [[s.get(f) for f in fields] for s in context["sources"]]:
        raise ValueError("重建的来源或阅读等级与当时实际请求不匹配")
    return project


def validate(project, payload):
    try:
        workflow.validate_payload(payload, project)
        return {"accepted": True}
    except (ValueError, TypeError) as exc:
        return {"accepted":False, "reason":str(exc)}


def replay():
    rows = []
    for call in read(ARCHIVE / "model-calls.json"):
        item = read(ARCHIVE / "model-audit" / (call["id"] + ".json"))
        captured = item["response_capture"]
        body = captured["text"].encode()
        if hashlib.sha256(body).hexdigest() != captured["saved_sha256"]:
            raise ValueError("归档输出指纹失配")
        messages = item["messages"]
        if hashlib.sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest() != call["input_sha256"]:
            raise ValueError("原请求指纹失配")
        ctx = json.loads(messages[-1]["content"].split("\n",1)[1])
        project = reconstruct(read(ARCHIVE / call["case"] / "project.json"), ctx)
        row = {"case":call["case"],"id":call["id"],"input_sha256":call["input_sha256"],"captured_sha256":captured["saved_sha256"],
               "notes_in_original_request":len(ctx["reading_notes"]),"historical_status":call["status"]}
        if "parsed_response" not in item:
            row.update(strict={"accepted":False,"reason":"服务端未返回可解析提议"},
                       prose_only={"accepted":False,"reason":"服务端未返回可解析提议"},
                       with_normalization={"accepted":False,"reason":"服务端未返回可解析提议"}, normalizations=[])
        else:
            payload = item["parsed_response"]
            if json.loads(body) != payload:
                raise ValueError("解析的提议与原始返回不匹配")
            cleaned, actions = verification_pipeline.canonicalize_known_source_echoes(payload, project)
            prose_only = copy.deepcopy(cleaned)
            for original, text_only in zip(payload["topics"], prose_only["topics"], strict=True):
                for a,b in zip(original.get("evidence", []),text_only.get("evidence", []),strict=True):
                    b["source_id"] = a["source_id"]
            row.update(strict=validate(project,payload), prose_only=validate(project,prose_only),
                       with_normalization=validate(project,cleaned), normalizations=actions)
        rows.append(row)
    return {"run_at":datetime.now(timezone.utc).isoformat(timespec="seconds"),"total":len(rows),
            "strict_passed":sum(r["strict"]["accepted"] for r in rows),
            "prose_only_passed":sum(r["prose_only"]["accepted"] for r in rows),
            "normalized_passed":sum(r["with_normalization"]["accepted"] for r in rows),
            "scope":"同一批历史提议的离线结构与来源契约回放，零新模型调用。科学判断与新任务准确率另行评估。","calls":rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    target = parser.parse_args().output
    result = replay()
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write("\n")
    print(result["strict_passed"], result["normalized_passed"], "/", result["total"])
