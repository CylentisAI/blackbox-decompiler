#!/usr/bin/env python3
"""Render the chat-oriented canvas from ICM stage contracts."""
import argparse
import json
import re
from pathlib import Path

STAGE_BLOCK = re.compile(r"^\x60\x60\x60workflow-stage\s*\n(.*?)^\x60\x60\x60\s*$", re.M | re.S)
TEMPLATE = Path(__file__).resolve().parents[1] / "assets/workflow-canvas/canvas.html"


def render(catalog_path):
    catalog = json.loads(catalog_path.read_text())
    groups = []
    records = {}
    for relative_path in catalog["stages"]:
        path = catalog_path.parent / relative_path
        block = STAGE_BLOCK.search(path.read_text())
        if not block:
            raise ValueError(f"{path}: missing workflow-stage block")
        group = json.loads(block[1])
        stage_records = group.pop("records")
        if records.keys() & stage_records.keys():
            raise ValueError(f"{path}: duplicate decision ID")
        if set(group["nodes"]) != stage_records.keys() | {"in", "end"}:
            raise ValueError(f"{path}: decisions must match the stage nodes")
        records.update(stage_records)
        groups.append(group)
    by_key = {group["key"]: group for group in groups}
    if len(by_key) != len(groups) or any("." in key or not key for key in by_key):
        raise ValueError("Stage keys must be distinct, nonempty and contain no dots")
    for group in groups:
        for node in group["nodes"].values():
            for label, target in node["edges"]:
                key, decision = target.split(".", 1) if "." in target else (group["key"], target)
                if not label or key not in by_key or decision not in by_key[key]["nodes"]:
                    raise ValueError(f"{group['key']}: invalid route {label!r} to {target!r}")
    review = catalog.get("review")
    if review is not None:
        approved = review.get("approved", [])
        if approved != list(by_key)[:len(approved)]:
            raise ValueError("Approved stages must be a prefix of the workflow")
        answers = review.get("answers", {})
        if answers.keys() - records.keys():
            raise ValueError("Review answers must refer to known decisions")
        for key in approved:
            ids = by_key[key]["nodes"].keys() - {"in", "end"}
            if not all(answers.get(decision, "").strip() for decision in ids):
                raise ValueError(f"{key}: approved stages require every decision to be answered")
        current = next((key for key in by_key if key not in approved), None)
        current_ids = [key for key in by_key[current]["nodes"] if key in records] if current else []
        awaiting_answers = any(not answers.get(key, "").strip() for key in current_ids)
        visible_ids = {decision for key in approved for decision in by_key[key]["nodes"]} | set(current_ids)
        if answers.keys() - visible_ids:
            raise ValueError("Locked stages cannot have approved answers")
        mode = review.get("mode", "auto")
        if mode not in {"auto", "human"}:
            raise ValueError("Review mode must be auto or human")
        for group in groups:
            for key, decision in group["nodes"].items():
                if key in answers:
                    decision["answer"] = answers[key]

    workflow = {
        "key": catalog["key"],
        "title": catalog["title"],
        "stages": list(by_key),
        **{k: catalog[k] for k in ("trace", "walk", "pauses", "omissions") if k in catalog},
    }
    data = {"title": catalog["title"], "status": catalog["status"],
            "groups": groups, "records": records, "workflows": [workflow]}
    if review is not None:
        data["review"] = {"approved": approved, "current": current, "awaitingAnswers": awaiting_answers,
                          "mode": mode}
    if "outputs" in catalog:
        for key, artifact in catalog["outputs"].items():
            if key not in by_key or not isinstance(artifact, dict) or not artifact.get("href"):
                raise ValueError(f"Invalid generated handoff for stage {key}")
        data["outputs"] = catalog["outputs"]
    if "progress_file" in catalog:
        progress_file = catalog["progress_file"]
        progress = json.loads((catalog_path.parent / progress_file).read_text())
        valid_states = {"pending", "ready", "working", "attention", "done"}
        for decision_id, entry in progress["nodes"].items():
            if decision_id not in records or entry.get("state") not in valid_states:
                raise ValueError(f"Invalid run progress for {decision_id}")
        data.update(progress=progress, progressFile=progress_file)
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    output = catalog_path.with_suffix(".html")
    output.write_text(TEMPLATE.read_text().replace("__WORKFLOW_DATA__", payload, 1))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    print(render(parser.parse_args().catalog))
