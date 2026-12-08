"""Self-Contained Dark-Mode Interactive REA Canvas HTML Compiler Emitter.

Generates `compiled/rea-canvas.html` with:
- Top telemetry strip (Proven Certificates, Replay Accuracy %, False Positive Rate,
  Contradictions Found, Pareto Frontier Candidates)
- Filterable Decision Graph cards with PROVEN / ABSTAIN / UNPROVEN certificate
  badges, Xref evidence counts, predicate rules, obligations, counterexamples,
  and pass/fail/abstain routes
- Interactive Contradictions & Replay Diff drilldown table with expandable
  `actionable_trace` JSON inspection.
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from engine.compilers.base import CompilerEmitter, register_emitter
from engine.schema import (
    CertificateReport,
    DecisionGraph,
    FalsificationReport,
    ReplayCase,
    ReplayReport,
    XrefReport,
)


def _safe_json_for_script(data: Any) -> str:
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


class CanvasEmitter(CompilerEmitter):
    """Emit self-contained dark-mode interactive HTML report (`rea-canvas.html`)."""

    name = "canvas"
    description = "Generates self-contained dark-mode interactive compiled/rea-canvas.html."

    def emit(
        self,
        *,
        graph: DecisionGraph,
        cert_report: CertificateReport,
        replay_report: ReplayReport | None,
        xref_report: XrefReport | None,
        out_dir: Path,
        replay_cases: list[ReplayCase] | None = None,
        pareto_report: dict[str, Any] | None = None,
        falsification_report: FalsificationReport | None = None,
    ) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        canvas_path = out_dir / "rea-canvas.html"

        cert_map = cert_report.by_node_id()
        fals_map = falsification_report.by_node_id() if falsification_report else {}
        support_counts = xref_report.decision_support_counts if xref_report else {}
        contradictions = [c.to_dict() for c in xref_report.contradictions] if xref_report else []
        diffs = [d.to_dict() for d in replay_report.diffs] if replay_report else []
        slop_ledger = list(falsification_report.slop_kill_ledger) if falsification_report else []

        nodes_view = []
        for node in graph.nodes:
            cert = cert_map.get(node.id)
            verdict = fals_map.get(node.id)
            nodes_view.append(
                {
                    "id": node.id,
                    "stage": node.stage,
                    "title": node.title,
                    "question": node.question,
                    "status": cert.status if cert else "UNPROVEN",
                    "falsification_status": verdict.status if verdict else "SURVIVED",
                    "causal_bridge_status": verdict.causal_bridge_status if verdict else "N/A",
                    "claimed_domain": verdict.claimed_domain if verdict else node.mechanism_domain,
                    "observed_win_domains": verdict.observed_win_domains if verdict else [],
                    "specificity_score": verdict.specificity_score if verdict else None,
                    "contrast_summary": verdict.contrast_summary if verdict else "",
                    "confounder_check": node.confounder_check,
                    "counter_seam": node.counter_seam,
                    "reasons": cert.reasons if cert else [],
                    "artifact_hashes": cert.artifact_hashes if cert else {},
                    "evidence_count": support_counts.get(node.id, len(node.evidence_ids)),
                    "owner_required": node.owner_required,
                    "cues": node.cues,
                    "predicates": [p.to_dict() for p in node.predicates],
                    "obligation": node.obligation,
                    "counterexample_check": node.counterexample_check,
                    "on_pass": node.on_pass,
                    "on_fail": node.on_fail,
                    "on_abstain": node.on_abstain,
                }
            )

        telemetry = {
            "case_id": graph.case_id,
            "domain": graph.domain,
            "version": graph.version,
            "proven_count": cert_report.proven_count,
            "abstain_count": cert_report.abstain_count,
            "unproven_count": cert_report.unproven_count,
            "total_nodes": len(graph.nodes),
            "gate_passed": cert_report.gate_passed,
            "falsifier_survived": (
                falsification_report.survived_count if falsification_report else len(graph.nodes)
            ),
            "falsifier_killed": (
                falsification_report.killed_slop_count if falsification_report else 0
            ),
            "falsifier_abstain": (
                falsification_report.abstain_count if falsification_report else 0
            ),
            "falsifier_causal_leap": (
                falsification_report.causal_leap_count if falsification_report else 0
            ),
            "replay_accuracy_pct": (
                round(replay_report.accuracy * 100, 1) if replay_report else None
            ),
            "false_positive_rate_pct": (
                round(replay_report.false_positive_rate * 100, 1) if replay_report else None
            ),
            "abstention_rate_pct": (
                round(replay_report.abstention_rate * 100, 1) if replay_report else None
            ),
            "contradictions_count": len(contradictions),
            "pareto_frontier_count": (
                pareto_report.get("pareto_frontier_count", 0) if pareto_report else 0
            ),
            "pareto_best_accuracy_pct": (
                round(pareto_report["best_metrics"]["accuracy"] * 100, 1)
                if pareto_report and pareto_report.get("best_metrics")
                else None
            ),
        }

        embedded = {
            "telemetry": telemetry,
            "nodes": nodes_view,
            "contradictions": contradictions,
            "slop_kill_ledger": slop_ledger,
            "diffs": diffs,
            "pareto_frontier": (
                [
                    {k: v for k, v in c.items() if k != "graph_snapshot"}
                    for c in pareto_report.get("pareto_frontier", [])
                ]
                if pareto_report
                else []
            ),
        }

        title_esc = html.escape(f"REA Canvas — {graph.case_id}")
        json_blob = _safe_json_for_script(embedded)

        doc = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{title_esc}</title>
<style>
  :root {{
    --bg: #0b0f17;
    --panel: #121826;
    --panel-alt: #182133;
    --border: #263248;
    --text: #e6edf7;
    --muted: #93a4be;
    --proven: #22c55e;
    --abstain: #f59e0b;
    --unproven: #ef4444;
    --accent: #38bdf8;
    --mono: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    --sans: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    background: var(--bg);
    color: var(--text);
    font-family: var(--sans);
    line-height: 1.5;
  }}
  header {{
    padding: 20px 28px;
    border-bottom: 1px solid var(--border);
    background: linear-gradient(180deg, #101726 0%, #0b0f17 100%);
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 12px;
  }}
  header h1 {{ margin: 0; font-size: 20px; letter-spacing: 0.2px; }}
  .subtitle {{ color: var(--muted); font-size: 13px; }}
  .pill {{
    display: inline-block;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.4px;
    text-transform: uppercase;
  }}
  .pill-PROVEN {{ background: rgba(34,197,94,.16); color: var(--proven); border: 1px solid rgba(34,197,94,.4); }}
  .pill-ABSTAIN {{ background: rgba(245,158,11,.16); color: var(--abstain); border: 1px solid rgba(245,158,11,.4); }}
  .pill-UNPROVEN {{ background: rgba(239,68,68,.16); color: var(--unproven); border: 1px solid rgba(239,68,68,.4); }}
  .pill-PASS {{ background: rgba(34,197,94,.16); color: var(--proven); }}
  .pill-FAIL {{ background: rgba(239,68,68,.16); color: var(--unproven); }}
  main {{ max-width: 1280px; margin: 0 auto; padding: 24px 28px 60px; }}
  .telemetry {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 14px;
    margin-bottom: 28px;
  }}
  .metric {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }}
  .metric-label {{ color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; }}
  .metric-val {{ font-size: 26px; font-weight: 700; margin-top: 6px; }}
  .metric-sub {{ color: var(--muted); font-size: 12px; margin-top: 2px; }}
  .section-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
    margin: 28px 0 14px;
  }}
  .section-head h2 {{ margin: 0; font-size: 16px; color: var(--accent); text-transform: uppercase; letter-spacing: 0.6px; }}
  .filters {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .btn {{
    background: var(--panel-alt);
    color: var(--text);
    border: 1px solid var(--border);
    padding: 6px 12px;
    border-radius: 7px;
    font-size: 12px;
    cursor: pointer;
  }}
  .btn.active, .btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  .cards {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(360px, 1fr));
    gap: 16px;
  }}
  .card {{
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 12px;
    padding: 16px 18px;
    display: flex;
    flex-direction: column;
    gap: 10px;
  }}
  .card-top {{ display: flex; justify-content: space-between; align-items: flex-start; gap: 10px; }}
  .card-stage {{ color: var(--accent); font-family: var(--mono); font-size: 11px; }}
  .card-title {{ font-size: 16px; font-weight: 700; margin: 2px 0; }}
  .card-q {{ color: var(--muted); font-size: 13px; }}
  .code-list {{
    background: #0d1320;
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 10px 12px;
    font-family: var(--mono);
    font-size: 12px;
    overflow-x: auto;
  }}
  .routes {{
    display: grid;
    grid-template-columns: repeat(3, 1fr);
    gap: 8px;
    font-size: 12px;
  }}
  .route-box {{
    background: var(--panel-alt);
    border: 1px solid var(--border);
    border-radius: 7px;
    padding: 6px 8px;
  }}
  .route-box span {{ display: block; color: var(--muted); font-size: 10px; text-transform: uppercase; }}
  .meta-line {{ font-size: 12px; color: var(--muted); }}
  table {{
    width: 100%;
    border-collapse: collapse;
    background: var(--panel);
    border: 1px solid var(--border);
    border-radius: 10px;
    overflow: hidden;
    font-size: 13px;
  }}
  th, td {{
    padding: 10px 12px;
    border-bottom: 1px solid var(--border);
    text-align: left;
    vertical-align: top;
  }}
  th {{ background: var(--panel-alt); color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.4px; }}
  tr:last-child td {{ border-bottom: none; }}
  pre.trace {{
    margin: 8px 0 0;
    padding: 10px;
    background: #090d14;
    border: 1px solid var(--border);
    border-radius: 7px;
    font-family: var(--mono);
    font-size: 11px;
    white-space: pre-wrap;
    word-break: break-word;
    display: none;
  }}
  pre.trace.open {{ display: block; }}
  .empty {{ color: var(--muted); font-style: italic; padding: 14px; background: var(--panel); border: 1px solid var(--border); border-radius: 10px; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>REA Workflow Canvas · <span id="case-title"></span></h1>
    <div class="subtitle" id="case-sub"></div>
  </div>
  <div id="gate-badge"></div>
</header>
<main>
  <section class="telemetry" id="telemetry-strip"></section>

  <div class="section-head">
    <h2>Decision Graph &amp; Certificates</h2>
    <div class="filters" id="node-filters">
      <button class="btn active" data-filter="ALL">All</button>
      <button class="btn" data-filter="PROVEN">Proven</button>
      <button class="btn" data-filter="ABSTAIN">Abstain</button>
      <button class="btn" data-filter="UNPROVEN">Unproven</button>
    </div>
  </div>
  <section class="cards" id="decision-cards"></section>

  <div class="section-head">
    <h2>Xref Contradictions</h2>
  </div>
  <section id="contradictions-panel"></section>

  <div class="section-head">
    <h2>Reviewer-2 Slop-Kill Ledger</h2>
  </div>
  <section id="slop-panel"></section>

  <div class="section-head">
    <h2>Shadow Replay &amp; Actionable Trace Drilldown</h2>
    <div class="filters" id="diff-filters">
      <button class="btn active" data-diff-filter="ALL">All Cases</button>
      <button class="btn" data-diff-filter="MISMATCH">Mismatches Only</button>
      <button class="btn" data-diff-filter="ABSTAINED">Abstained</button>
    </div>
  </div>
  <section id="replay-panel"></section>

  <div class="section-head">
    <h2>Pareto Frontier Candidates</h2>
  </div>
  <section id="pareto-panel"></section>
</main>
<script>
const DATA = {json_blob};

function esc(str) {{
  return String(str ?? "").replace(/[&<>\"']/g, s => ({{
    "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;"
  }}[s]));
}}

const t = DATA.telemetry;
document.getElementById("case-title").textContent = t.case_id;
document.getElementById("case-sub").textContent = `Domain: ${{t.domain}} · Version ${{t.version}}`;
document.getElementById("gate-badge").innerHTML = t.gate_passed
  ? '<span class="pill pill-PROVEN">Certificate Gate: Passed</span>'
  : '<span class="pill pill-UNPROVEN">Certificate Gate: Blocked</span>';

const metrics = [
  {{ label: "Proven Certificates", val: `${{t.proven_count}} / ${{t.total_nodes}}`, sub: `${{t.abstain_count}} abstain · ${{t.unproven_count}} unproven` }},
  {{ label: "Reviewer-2 Slop Filter", val: `${{t.falsifier_survived}} survived`, sub: `${{t.falsifier_killed}} killed slop · ${{t.falsifier_abstain}} no-contrast · ${{t.falsifier_causal_leap}} causal-leap` }},
  {{ label: "Replay Accuracy", val: t.replay_accuracy_pct === null ? "N/A" : `${{t.replay_accuracy_pct}}%`, sub: t.abstention_rate_pct === null ? "No replay run" : `Abstention ${{t.abstention_rate_pct}}%` }},
  {{ label: "False Positive Rate", val: t.false_positive_rate_pct === null ? "N/A" : `${{t.false_positive_rate_pct}}%`, sub: "Blind shadow replay" }},
  {{ label: "Contradictions Found", val: String(t.contradictions_count), sub: "Xref actor/rule audit" }},
  {{ label: "Pareto Frontier", val: String(t.pareto_frontier_count), sub: t.pareto_best_accuracy_pct === null ? "Run optimize" : `Best accuracy ${{t.pareto_best_accuracy_pct}}%` }},
];
document.getElementById("telemetry-strip").innerHTML = metrics.map(m => `
  <div class="metric">
    <div class="metric-label">${{esc(m.label)}}</div>
    <div class="metric-val">${{esc(m.val)}}</div>
    <div class="metric-sub">${{esc(m.sub)}}</div>
  </div>
`).join("");

function renderNodes(filter) {{
  const list = filter === "ALL" ? DATA.nodes : DATA.nodes.filter(n => n.status === filter);
  const el = document.getElementById("decision-cards");
  if (!list.length) {{
    el.innerHTML = '<div class="empty">No decision nodes match this filter.</div>';
    return;
  }}
  el.innerHTML = list.map(n => `
    <article class="card">
      <div class="card-top">
        <div>
          <div class="card-stage">${{esc(n.stage)}} · ${{esc(n.id)}}</div>
          <div class="card-title">${{esc(n.title)}}</div>
        </div>
        <div>
          <span class="pill pill-${{esc(n.status)}}">${{esc(n.status)}}</span>
          ${{n.falsification_status && n.falsification_status !== "SURVIVED"
            ? `<span class="pill pill-${{n.falsification_status === "KILLED_SLOP" ? "UNPROVEN" : "ABSTAIN"}}" style="margin-left:6px">${{esc(n.falsification_status)}}</span>`
            : ""}}
        </div>
      </div>
      <div class="card-q">${{esc(n.question)}}</div>
      <div class="code-list">${{
        n.predicates.length
          ? n.predicates.map(p => `${{esc(p.field)}} ${{esc(p.op)}} ${{esc(JSON.stringify(p.value))}}`).join("<br/>")
          : "<em>Owner gate only (no automated predicate)</em>"
      }}</div>
      <div class="routes">
        <div class="route-box"><span>On Pass</span><strong>${{esc(n.on_pass)}}</strong></div>
        <div class="route-box"><span>On Fail</span><strong>${{esc(n.on_fail)}}</strong></div>
        <div class="route-box"><span>On Abstain</span><strong>${{esc(n.on_abstain)}}</strong></div>
      </div>
      <div class="meta-line"><strong>Xref Evidence:</strong> ${{n.evidence_count}} obs · <strong>Owner Gate:</strong> ${{n.owner_required ? "Yes" : "No"}} · <strong>Specificity:</strong> ${{n.specificity_score === null ? "—" : Math.round(n.specificity_score * 100) + "%"}} · <strong>Causal Bridge:</strong> ${{esc(n.causal_bridge_status || "N/A")}}${{n.claimed_domain ? ` (${{esc(n.claimed_domain)}})` : ""}}</div>
      <div class="meta-line"><strong>Obligation:</strong> ${{esc(n.obligation || "—")}}</div>
      <div class="meta-line"><strong>Counterexample:</strong> ${{esc(n.counterexample_check || "—")}}</div>
      ${{n.confounder_check ? `<div class="meta-line"><strong>Confounder Check:</strong> ${{esc(n.confounder_check)}}</div>` : ""}}
      ${{n.counter_seam ? `<div class="meta-line"><strong>Counter-Seam:</strong> ${{esc(n.counter_seam)}}</div>` : ""}}
      <div class="meta-line"><strong>Certificate Basis:</strong> ${{esc((n.reasons || []).join(" | "))}}</div>
    </article>
  `).join("");
}}
renderNodes("ALL");

document.querySelectorAll("#node-filters .btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll("#node-filters .btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    renderNodes(btn.dataset.filter);
  }});
}});

const cPanel = document.getElementById("contradictions-panel");
if (!DATA.contradictions.length) {{
  cPanel.innerHTML = '<div class="empty">No Xref contradictions detected.</div>';
}} else {{
  cPanel.innerHTML = `<table>
    <thead><tr><th>ID</th><th>Kind</th><th>Severity</th><th>Cue</th><th>Nodes</th><th>Actors</th><th>Summary</th></tr></thead>
    <tbody>${{DATA.contradictions.map(c => `
      <tr>
        <td><code>${{esc(c.id)}}</code></td>
        <td>${{esc(c.kind)}}</td>
        <td><span class="pill pill-${{c.severity === "high" ? "UNPROVEN" : "ABSTAIN"}}">${{esc(c.severity)}}</span></td>
        <td><code>${{esc(c.cue)}}</code></td>
        <td>${{esc((c.node_ids || []).join(", "))}}</td>
        <td>${{esc((c.actors || []).join(", "))}}</td>
        <td>${{esc(c.summary)}}</td>
      </tr>
    `).join("")}}</tbody>
  </table>`;
}}

const sPanel = document.getElementById("slop-panel");
if (!DATA.slop_kill_ledger || !DATA.slop_kill_ledger.length) {{
  sPanel.innerHTML = '<div class="empty">All candidate hypotheses survived Reviewer-2 falsification (0 tourist/slop claims killed).</div>';
}} else {{
  sPanel.innerHTML = `<table>
    <thead><tr><th>Node</th><th>Verdict</th><th>Causal Bridge</th><th>Generality Risk</th><th>Slop Flags</th><th>Why Killed / Downgraded</th><th>Remediation</th></tr></thead>
    <tbody>${{DATA.slop_kill_ledger.map(s => `
      <tr>
        <td><code>${{esc(s.node_id)}}</code><br/><span class="meta-line">${{esc(s.title)}}</span></td>
        <td><span class="pill pill-${{s.status === "KILLED_SLOP" ? "UNPROVEN" : "ABSTAIN"}}">${{esc(s.status)}}</span></td>
        <td><code>${{esc(s.causal_bridge_status || "N/A")}}</code>${{s.claimed_domain ? `<br/><span class="meta-line">${{esc(s.claimed_domain)}}</span>` : ""}}</td>
        <td>${{Math.round((s.generality_risk || 0) * 100)}}%</td>
        <td><code>${{esc((s.slop_flags || []).join(", "))}}</code></td>
        <td>${{esc((s.reasons || []).join(" "))}}</td>
        <td>${{esc(s.remediation || "—")}}</td>
      </tr>
    `).join("")}}</tbody>
  </table>`;
}}

function renderDiffs(mode) {{
  let rows = DATA.diffs;
  if (mode === "MISMATCH") rows = rows.filter(d => !d.matched);
  if (mode === "ABSTAINED") rows = rows.filter(d => d.abstained);
  const rPanel = document.getElementById("replay-panel");
  if (!rows.length) {{
    rPanel.innerHTML = '<div class="empty">No replay cases match this filter.</div>';
    return;
  }}
  rPanel.innerHTML = `<table>
    <thead><tr><th>Case ID</th><th>Predicted</th><th>Expected</th><th>Status</th><th>Failed Nodes</th><th>Actionable Trace</th></tr></thead>
    <tbody>${{rows.map((d, idx) => `
      <tr>
        <td><code>${{esc(d.case_id)}}</code></td>
        <td><code>${{esc(d.predicted)}}</code></td>
        <td><code>${{esc(d.expected)}}</code></td>
        <td><span class="pill pill-${{d.matched ? "PASS" : (d.abstained ? "ABSTAIN" : "FAIL")}}">${{d.matched ? "MATCH" : (d.abstained ? "ABSTAIN" : "DIFF")}}</span></td>
        <td>${{esc((d.failed_nodes || []).join(", ") || "—")}}</td>
        <td>
          <button class="btn toggle-trace" data-tid="trace-${{idx}}">Inspect Trace</button>
          <pre class="trace" id="trace-${{idx}}">${{esc(JSON.stringify(d.actionable_trace, null, 2))}}</pre>
        </td>
      </tr>
    `).join("")}}</tbody>
  </table>`;
  rPanel.querySelectorAll(".toggle-trace").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const pre = document.getElementById(btn.dataset.tid);
      pre.classList.toggle("open");
    }});
  }});
}}
renderDiffs("ALL");

document.querySelectorAll("#diff-filters .btn").forEach(btn => {{
  btn.addEventListener("click", () => {{
    document.querySelectorAll("#diff-filters .btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    renderDiffs(btn.dataset.diffFilter);
  }});
}});

const pPanel = document.getElementById("pareto-panel");
if (!DATA.pareto_frontier.length) {{
  pPanel.innerHTML = '<div class="empty">No Pareto optimization candidates recorded yet.</div>';
}} else {{
  pPanel.innerHTML = `<table>
    <thead><tr><th>Candidate</th><th>Accuracy</th><th>FPR</th><th>Abstention</th><th>Complexity</th><th>Mutations</th></tr></thead>
    <tbody>${{DATA.pareto_frontier.map(c => `
      <tr>
        <td><code>${{esc(c.candidate_id)}}</code></td>
        <td>${{(c.accuracy * 100).toFixed(1)}}%</td>
        <td>${{(c.false_positive_rate * 100).toFixed(1)}}%</td>
        <td>${{(c.abstention_rate * 100).toFixed(1)}}%</td>
        <td>${{c.complexity}}</td>
        <td><code>${{esc(JSON.stringify(c.mutations))}}</code></td>
      </tr>
    `).join("")}}</tbody>
  </table>`;
}}
</script>
</body>
</html>
"""
        canvas_path.write_text(doc, encoding="utf-8")
        return [canvas_path]


register_emitter(CanvasEmitter())
