"""Formal Claim-Obligation-Certificate Verifier (NeurIPS Agent-as-a-Verifier style).

Audits every DecisionNode in a DecisionGraph against live disk files:
1. Every cited `evidence_id` resolves to an Observation -> SourceArtifact whose
   live SHA-256 on disk matches the recorded digest (tamper / drift check).
2. Non-empty `obligation` AND non-empty `counterexample_check`.
3. At least 1 deterministic `RulePredicate` OR explicit `owner_required=True`.
4. Any unresolved Xref contradiction referencing the node automatically
   downgrades it from `PROVEN` to `ABSTAIN` (never silently passing!).
"""

from __future__ import annotations

from pathlib import Path

from engine.schema import (
    Certificate,
    CertificateReport,
    DecisionGraph,
    XrefReport,
    sha256_file,
    write_json,
)
from engine.xref import build_xref


def verify_graph(
    graph: DecisionGraph,
    case_dir: Path | str,
    xref_report: XrefReport | None = None,
) -> CertificateReport:
    """Verify every DecisionNode and emit formal Certificates."""
    root = Path(case_dir).resolve()
    xref = xref_report if xref_report is not None else build_xref(graph)

    obs_by_id = {o.id: o for o in graph.observations}
    art_by_id = {a.id: a for a in graph.artifacts}

    contradictions_by_node: dict[str, list[str]] = {}
    for contradiction in xref.contradictions:
        for node_id in contradiction.node_ids:
            contradictions_by_node.setdefault(node_id, []).append(
                f"{contradiction.id} ({contradiction.kind}): {contradiction.summary}"
            )

    certificates: list[Certificate] = []

    for node in graph.nodes:
        reasons: list[str] = []
        artifact_hashes: dict[str, str] = {}
        hard_failures: list[str] = []

        # 1. Check obligation & counterexample_check
        obligation_checked = bool(node.obligation and node.obligation.strip())
        if not obligation_checked:
            hard_failures.append("Missing non-empty `obligation` statement.")

        counterexample_checked = bool(
            node.counterexample_check and node.counterexample_check.strip()
        )
        if not counterexample_checked:
            hard_failures.append("Missing non-empty `counterexample_check` falsifier.")

        # 2. Check executable predicate or explicit owner gate
        if not node.predicates and not node.owner_required:
            hard_failures.append(
                "Node must declare at least 1 deterministic RulePredicate or `owner_required=True`."
            )

        # 3. Check evidence chain & live SHA-256 hashes on disk
        if not node.evidence_ids:
            hard_failures.append("Node cites 0 evidence_ids.")
        else:
            for eid in node.evidence_ids:
                obs = obs_by_id.get(eid)
                if obs is None:
                    hard_failures.append(f"Unresolved evidence_id '{eid}' (no matching Observation).")
                    continue
                art = art_by_id.get(obs.artifact_id)
                if art is None:
                    hard_failures.append(
                        f"Observation '{eid}' references missing SourceArtifact '{obs.artifact_id}'."
                    )
                    continue

                disk_path = (root / art.path).resolve()
                if not disk_path.exists() or not disk_path.is_file():
                    hard_failures.append(
                        f"SourceArtifact '{art.id}' file missing on disk at '{art.path}'."
                    )
                    continue

                live_hash = sha256_file(disk_path)
                artifact_hashes[art.path] = live_hash
                if live_hash != art.sha256:
                    hard_failures.append(
                        f"SHA-256 mismatch for '{art.path}': recorded={art.sha256[:12]}... "
                        f"vs live={live_hash[:12]}... (tampered or stale evidence)."
                    )

        # 4. Determine Certificate status
        node_contradictions = contradictions_by_node.get(node.id, [])
        if hard_failures:
            status = "UNPROVEN"
            reasons.extend(hard_failures)
            if node_contradictions:
                reasons.extend(f"Contradiction: {c}" for c in node_contradictions)
        elif node_contradictions:
            status = "ABSTAIN"
            reasons.append(
                "Downgraded from PROVEN to ABSTAIN due to unresolved Xref contradiction(s)."
            )
            reasons.extend(f"Contradiction: {c}" for c in node_contradictions)
        else:
            status = "PROVEN"
            reasons.append(
                f"Verified {len(node.evidence_ids)} observation(s) across "
                f"{len(artifact_hashes)} SHA-256 matched artifact(s) with obligation & counterexample."
            )

        certificates.append(
            Certificate(
                node_id=node.id,
                status=status,
                artifact_hashes=artifact_hashes,
                obligation_checked=obligation_checked,
                counterexample_checked=counterexample_checked,
                reasons=reasons,
            )
        )

    proven_count = sum(1 for c in certificates if c.status == "PROVEN")
    unproven_count = sum(1 for c in certificates if c.status == "UNPROVEN")
    abstain_count = sum(1 for c in certificates if c.status == "ABSTAIN")

    gate_passed = len(certificates) > 0 and unproven_count == 0
    return CertificateReport(
        case_id=graph.case_id,
        proven_count=proven_count,
        unproven_count=unproven_count,
        abstain_count=abstain_count,
        certificates=certificates,
        gate_passed=gate_passed,
    )


def save_certificate_report(report: CertificateReport, out_path: Path) -> Path:
    """Persist certificates.json to disk."""
    return write_json(out_path, report.to_dict())
