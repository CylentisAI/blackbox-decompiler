"""Render a local read-only view of a Vault package or its exported JSON."""
import argparse
import json
from html import escape
from html.parser import HTMLParser
from pathlib import Path


class PackageParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.reading = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.reading = dict(attrs).get("id") == "WORKFLOW_DATA"

    def handle_endtag(self, tag):
        if tag == "script":
            self.reading = False

    def handle_data(self, data):
        if self.reading:
            self.parts.append(data)


def read_package(path):
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() in {".htm", ".html"}:
        parser = PackageParser()
        parser.feed(raw)
        raw = "".join(parser.parts)
        if not raw:
            raise ValueError("HTML has no WORKFLOW_DATA block")
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("meta"), dict):
        raise ValueError("Expected a Vault package with meta and steps")
    if not isinstance(data.get("steps"), list):
        raise ValueError("Expected a steps list")
    return data


def fields(record, labels):
    if not isinstance(record, dict):
        raise ValueError("Expected a record in the package")
    rows = []
    for key, label in labels:
        value = record.get(key)
        if value:
            rows.append(f"<dt>{label}</dt><dd>{escape(str(value))}</dd>")
    return "<dl>" + "".join(rows) + "</dl>" if rows else ""


def render(data):
    title = escape(str(data["meta"].get("title") or "Workflow"))
    cards = []
    for step in data["steps"]:
        details = fields(step, [
            ("current", "Action"), ("actor", "Owner"), ("tool", "Tool"),
            ("input", "Needs"), ("output", "Produces"), ("check", "Check"),
            ("next", "Next"), ("exception", "Exception"), ("evidence", "Evidence"),
            ("proposed", "Proposed change"), ("reason", "Reason"), ("proposedMode", "Proposed mode"),
        ])
        if details or step.get("name") or step.get("id"):
            name = escape(str(step.get("name") or step.get("id") or "Step"))
            cards.append(f"<li><details open><summary>{name}</summary>{details}</details></li>")
    judgment = fields(data.get("judgment", {}), [
        ("decision", "Decision"), ("signals", "Cues"), ("rule", "Criterion"),
        ("stop", "Stop when"), ("action", "Action"), ("authority", "Reviewer"),
        ("distrust", "Limits"), ("evidence", "Evidence")])
    questions = "".join(fields(q, [("question", "Question"), ("owner", "Owner"),
        ("blocks", "Blocks"), ("answer", "Answer")]) for q in data.get("questions", []))
    flow = "<ol>" + "".join(cards) + "</ol>" if cards else "<p>No steps recorded yet.</p>"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>:root{{color-scheme:light dark;font:16px/1.5 system-ui}}body{{max-width:46rem;margin:2rem auto;padding:0 1rem}}ol{{padding-left:2rem}}li{{padding:.5rem}}summary{{cursor:pointer;font-weight:600}}dt{{font-weight:600}}dd{{margin:0 0 .5rem;white-space:pre-wrap;overflow-wrap:anywhere}}</style>
<main><h1>{title}</h1>{fields(data['meta'], [('status','Status'),('readiness','Readiness')])}
<h2>Workflow</h2>{flow}
{('<h2>Human judgment</h2>'+judgment) if judgment else ''}
{('<h2>Questions</h2>'+questions) if questions else ''}</main></html>"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.resolve() == args.package.resolve():
        parser.error("Choose a separate output file")
    try:
        result = render(read_package(args.package))
        args.output.write_text(result, encoding="utf-8")
    except (OSError, ValueError, TypeError) as error:
        parser.exit(1, f"Could not render workflow: {error}\n")


if __name__ == "__main__":
    main()
