"""Portable Agent Skill Compiler Emitter.

Generates:
- `compiled/skill/SKILL.md`: Valid YAML frontmatter, stage-by-stage decision
  table, proven vs owner-approval gates, and CLI invocation guide.
- `compiled/skill/decision_contract.json`: Machine-readable contract bundling
  graph, certificates, Xref summary, and replay metrics.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from engine.compilers.base import CompilerEmitter, register_emitter
from engine.schema import (
    CertificateReport,
    DecisionGraph,
    FalsificationReport,
    ReplayCase,
    ReplayReport,
    XrefReport,
    write_json,
)


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "compiled-workflow"


def _format_predicates(predicates: list[Any]) -> str:
    if not predicates:
        return "_Owner judgment gate (no automated predicate)_"
    return "; ".join(f"`{p.field} {p.op} {p.value!r}`" for p in predicates)


class SkillEmitter(CompilerEmitter):
    """Emit portable SKILL.md + decision_contract.json package."""

    name = "skill"
    description = "Generates portable compiled/skill/SKILL.md and decision_contract.json."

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
        skill_dir = out_dir / "skill"
        skill_dir.mkdir(parents=True, exist_ok=True)
        skill_path = skill_dir / "SKILL.md"
        contract_path = skill_dir / "decision_contract.json"

        cert_by_node = cert_report.by_node_id()
        fals_by_node = falsification_report.by_node_id() if falsification_report else {}
        skill_name = _slugify(graph.case_id)

        proven_nodes = [
            n
            for n in graph.nodes
            if cert_by_node.get(n.id)
            and cert_by_node[n.id].status == "PROVEN"
            and (not fals_by_node.get(n.id) or fals_by_node[n.id].status == "SURVIVED")
        ]
        gated_nodes = [
            n
            for n in graph.nodes
            if n.owner_required
            or (cert_by_node.get(n.id) and cert_by_node[n.id].status != "PROVEN")
            or (fals_by_node.get(n.id) and fals_by_node[n.id].status != "SURVIVED")
        ]

        lines: list[str] = [
            "---",
            f"name: {skill_name}",
            f"description: Verified REA decision workflow for {graph.case_id} ({graph.domain}). Execute deterministic gates, enforce certificate abstentions, and escalate owner-required decisions.",
            "---",
            "",
            f"# {graph.case_id} — Verified Decision Workflow",
            "",
            f"- **Domain:** `{graph.domain}`",
            f"- **Version:** `{graph.version}`",
            f"- **Certificates:** `{cert_report.proven_count}` PROVEN · `{cert_report.abstain_count}` ABSTAIN · `{cert_report.unproven_count}` UNPROVEN (Gate Passed: `{cert_report.gate_passed}`)",
        ]
        if replay_report is not None:
            lines.append(
                f"- **Shadow Replay:** `{replay_report.accuracy * 100:.1f}%` accuracy "
                f"(`{replay_report.matched_count}/{replay_report.total_cases}`), "
                f"FPR `{replay_report.false_positive_rate * 100:.1f}%`, "
                f"Abstention `{replay_report.abstention_rate * 100:.1f}%`"
            )
        if xref_report is not None:
            lines.append(
                f"- **Xref Contradictions:** `{len(xref_report.contradictions)}` detected"
            )
        if falsification_report is not None:
            lines.append(
                f"- **Reviewer-2 Slop Filter:** `{falsification_report.survived_count}` SURVIVED · "
                f"`{falsification_report.killed_slop_count}` KILLED_SLOP · "
                f"`{falsification_report.abstain_count}` ABSTAIN_NO_CONTRAST · "
                f"`{falsification_report.causal_leap_count}` ABSTAIN_CAUSAL_LEAP"
            )

        lines.extend(
            [
                "",
                "## Stage-by-Stage Decision Table",
                "",
                "| Stage | Node | Certificate | Decision Question | Deterministic Predicates | Pass -> | Fail -> | Abstain -> |",
                "|---|---|---|---|---|---|---|---|",
            ]
        )

        for node in graph.nodes:
            cert = cert_by_node.get(node.id)
            cert_status = cert.status if cert else "UNPROVEN"
            preds = _format_predicates(node.predicates).replace("|", "\\|")
            q = node.question.replace("|", "\\|")
            lines.append(
                f"| `{node.stage}` | `{node.id}` ({node.title}) | **{cert_status}** | {q} | {preds} | `{node.on_pass}` | `{node.on_fail}` | `{node.on_abstain}` |"
            )

        lines.extend(["", "## Proven Automated Gates", ""])
        if proven_nodes:
            for node in proven_nodes:
                if node.owner_required:
                    continue
                seam = f" | Counter-seam: _{node.counter_seam}_" if node.counter_seam else ""
                lines.append(
                    f"- **`{node.id}` ({node.title})**: Obligation: _{node.obligation}_ | Counterexample check: _{node.counterexample_check}_{seam}"
                )
        else:
            lines.append("- _No fully automated PROVEN nodes._")

        lines.extend(["", "## Owner-Approval & Abstention Gates", ""])
        if gated_nodes:
            for node in gated_nodes:
                cert = cert_by_node.get(node.id)
                verdict = fals_by_node.get(node.id)
                status = cert.status if cert else "UNPROVEN"
                reasons_parts: list[str] = list(cert.reasons) if cert else ["Unverified"]
                fals_tag = ""
                if verdict is not None and verdict.status != "SURVIVED":
                    fals_tag = f", `falsifier={verdict.status}`, `causal_bridge={verdict.causal_bridge_status}`"
                    reasons_parts.extend(verdict.reasons)
                why = "; ".join(reasons_parts)
                lines.append(
                    f"- **`{node.id}` ({node.title})** [`{status}`, `owner_required={node.owner_required}`{fals_tag}]: Route to `{node.on_abstain}`. Basis: {why}"
                )
        else:
            lines.append("- _No owner-gated or abstaining nodes._")

        if falsification_report is not None and falsification_report.slop_kill_ledger:
            lines.extend(["", "## Reviewer-2 Slop-Kill Ledger (Rejected / Do Not Ship)", ""])
            for item in falsification_report.slop_kill_ledger:
                flags = ", ".join(item.get("slop_flags", [])) or "none"
                bridge = item.get("causal_bridge_status", "N/A")
                why = " ".join(item.get("reasons", []))
                lines.append(
                    f"- **`{item['node_id']}` ({item['title']})** [`{item['status']}` · causal_bridge: `{bridge}` · flags: `{flags}`]: {why}"
                )

        lines.extend(
            [
                "",
                "## CLI Invocation",
                "",
                "Evaluate a new case JSON directly with the compiled zero-dependency evaluator:",
                "",
                "```sh",
                'python compiled/evaluator.py \'{"example_field": 123}\'',
                "```",
                "",
                "Or run the full REA verification & replay pipeline from the repository root:",
                "",
                "```sh",
                f"python -m engine run-all <case_dir>",
                "```",
                "",
            ]
        )

        skill_path.write_text("\n".join(lines), encoding="utf-8")

        contract_payload: dict[str, Any] = {
            "case_id": graph.case_id,
            "domain": graph.domain,
            "version": graph.version,
            "adapters_used": graph.adapters_used,
            "gate_passed": cert_report.gate_passed,
            "certificates": cert_report.to_dict(),
            "xref_summary": (
                {
                    "contradiction_count": len(xref_report.contradictions),
                    "contradictions": [c.to_dict() for c in xref_report.contradictions],
                    "cue_frequencies": xref_report.cue_frequencies,
                    "decision_support_counts": xref_report.decision_support_counts,
                }
                if xref_report is not None
                else None
            ),
            "replay_summary": (
                {
                    "total_cases": replay_report.total_cases,
                    "matched_count": replay_report.matched_count,
                    "accuracy": replay_report.accuracy,
                    "precision": replay_report.precision,
                    "false_positive_rate": replay_report.false_positive_rate,
                    "abstention_rate": replay_report.abstention_rate,
                    "coverage": replay_report.coverage,
                }
                if replay_report is not None
                else None
            ),
            "pareto_summary": (
                {
                    "backend": pareto_report.get("backend"),
                    "best_candidate_id": pareto_report.get("best_candidate_id"),
                    "best_metrics": pareto_report.get("best_metrics"),
                    "pareto_frontier_count": pareto_report.get("pareto_frontier_count"),
                }
                if pareto_report is not None
                else None
            ),
            "falsification": (
                falsification_report.to_dict() if falsification_report is not None else None
            ),
            "nodes": [n.to_dict() for n in graph.nodes],
        }
        write_json(contract_path, contract_payload)
        return [skill_path, contract_path]


register_emitter(SkillEmitter())
