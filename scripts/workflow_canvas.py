#!/usr/bin/env python3
"""Render the chat-oriented canvas from ICM stage contracts."""
import argparse
import hashlib
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

STAGE_BLOCK = re.compile(r"^\x60\x60\x60workflow-stage\s*\n(.*?)^\x60\x60\x60\s*$", re.M | re.S)
TEMPLATE = Path(__file__).resolve().parents[1] / "assets/workflow-canvas/canvas.html"


def has_text(value):
    return isinstance(value, str) and bool(value.strip())


def local_file(directory, href):
    if not has_text(href):
        return None
    link = urlsplit(href)
    path = Path(unquote(link.path))
    candidate = directory / path
    if not (link.scheme or link.netloc or path.is_absolute()) and candidate.is_file():
        return candidate
    return None


def verify_revision(path, expected, name):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"{name}: SHA-256 must match the reviewed file revision")


def verify_quality(catalog_path, catalog, groups, records, approved, progress, *, final):
    verification = catalog.get("verification")
    if verification is None and not final:
        return None
    if not isinstance(verification, dict) or not isinstance(verification.get("evidence"), dict):
        raise ValueError("Production verification requires a verification.evidence object")

    directory = catalog_path.parent
    evidence = verification["evidence"]
    if evidence.keys() - records.keys():
        raise ValueError("Verification evidence must refer to known requisites")
    for group in groups:
        ids = group["nodes"].keys() - {"in", "end"}
        if not ids or (len(ids) == 1 and not has_text(group.get("singleRequisiteReason"))):
            raise ValueError(f"{group['key']}: give independent requisites their own rows or explain an atomic stage")
        titles = set()
        for decision_id in ids:
            record = records[decision_id]
            if not all(has_text(record.get(field)) for field in ("title", "check", "onFail")):
                raise ValueError(f"{decision_id}: each requisite needs a title, check, and failure route")
            title = " ".join(record["title"].casefold().split())
            if title in titles:
                raise ValueError(f"{decision_id}: duplicate requisite title in {group['key']}")
            titles.add(title)

    verified = set()
    for decision_id, entry in evidence.items():
        if not isinstance(entry, dict) or not has_text(entry.get("observation")):
            raise ValueError(f"{decision_id}: record what was observed")
        if entry.get("result") not in {"pass", "inapplicable"}:
            raise ValueError(f"{decision_id}: only a passed or conditionally inapplicable check can be verified")
        if entry["result"] == "inapplicable" and not has_text(records[decision_id].get("inapplicableWhen")):
            raise ValueError(f"{decision_id}: contract does not permit this check to be inapplicable")
        path = local_file(directory, entry.get("href"))
        if path is None:
            raise ValueError(f"{decision_id}: verification requires an existing local evidence file")
        verify_revision(path, entry.get("sha256"), decision_id)
        verified.add(decision_id)

    for decision_id, entry in progress.get("nodes", {}).items():
        if entry["state"] == "done" and decision_id not in verified:
            raise ValueError(f"{decision_id}: cannot display a completion tick without verification evidence")
    outputs = catalog.get("outputs", {})
    for group in groups:
        key = group["key"]
        if key not in approved:
            if key in outputs:
                raise ValueError(f"{key}: cannot label a handoff as delivered before its stage passes")
            continue
        if group.get("planned"):
            raise ValueError(f"{key}: a planned stage cannot be approved")
        ids = group["nodes"].keys() - {"in", "end"}
        for decision_id in sorted(ids):
            state = progress.get("nodes", {}).get(decision_id, {}).get("state", "done")
            if decision_id not in verified or state != "done":
                raise ValueError(f"{decision_id}: approved stage contains an unverified or failed check")
        output = outputs.get(key, {})
        href = output.get("href")
        path = local_file(directory, href)
        if path is not None:
            verify_revision(path, output.get("sha256"), key)
            continue
        link = urlsplit(href) if has_text(href) else None
        if not (link and link.scheme == "https" and link.netloc and has_text(output.get("revision"))):
            raise ValueError(f"{key}: approved stage requires a local handoff or an HTTPS artifact with a recorded revision")
    if final and (not groups or len(approved) != len(groups)):
        raise ValueError("Final production verification requires every stage to pass")
    return evidence


def render(catalog_path, *, verify_run=False, legacy_review=False):
    catalog = json.loads(catalog_path.read_text())
    if legacy_review and (verify_run or "verification" in catalog):
        raise ValueError("Historical review mode cannot bypass a production verification record")
    if not legacy_review and "verification" not in catalog and (
        "review" in catalog or catalog.get("outputs") or "progress_file" in catalog
    ):
        raise ValueError("Run catalogues require verification.evidence. Use --legacy-review only to view historical records.")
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
    approved = []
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
    progress = {}
    if "progress_file" in catalog:
        progress_file = catalog["progress_file"]
        progress = json.loads((catalog_path.parent / progress_file).read_text())
        valid_states = {"pending", "ready", "working", "attention", "done"}
        for decision_id, entry in progress["nodes"].items():
            if decision_id not in records or entry.get("state") not in valid_states:
                raise ValueError(f"Invalid run progress for {decision_id}")
        data.update(progress=progress, progressFile=progress_file)
    if legacy_review:
        data["status"] = "Historical record · production evidence unchecked"
        progress.pop("summary", None)
        data.pop("progressFile", None)
    evidence = verify_quality(catalog_path, catalog, groups, records, approved, progress, final=verify_run)
    if evidence is not None:
        data["verificationEvidence"] = evidence
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    output = catalog_path.with_suffix(".html")
    output.write_text(TEMPLATE.read_text().replace("__WORKFLOW_DATA__", payload, 1))
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("--verify-run", action="store_true",
                        help="require a fully verified production run before rendering")
    parser.add_argument("--legacy-review", action="store_true",
                        help="display a historical record without production verification")
    args = parser.parse_args()
    try:
        print(render(args.catalog, verify_run=args.verify_run, legacy_review=args.legacy_review))
    except ValueError as error:
        parser.exit(1, f"{error}\n")
