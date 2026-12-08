"""Historical Shadow Replay & Diff Harness.

Evaluates a DecisionGraph deterministically and blind on historical ReplayCases,
abstaining cleanly whenever required fields are missing or certificates are not
PROVEN, and generating structured `actionable_trace` (Actionable Side Information)
for every mismatch.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any

from engine.schema import (
    CertificateReport,
    DecisionGraph,
    DecisionNode,
    FalsificationReport,
    ReplayCase,
    ReplayDiff,
    ReplayReport,
    RulePredicate,
    read_json,
    write_json,
)

POSITIVE_DECISIONS: frozenset[str] = frozenset(
    {"APPROVE", "APPROVED", "PASS", "LAUNCH", "SCALE", "ACCEPT", "WIN", "GO"}
)
ABSTAIN_DECISIONS: frozenset[str] = frozenset(
    {"ABSTAIN", "ESCALATE_OWNER", "ESCALATE", "OWNER_REVIEW", "HOLD_FOR_OWNER"}
)


def _is_positive(decision: str) -> bool:
    return decision.strip().upper() in POSITIVE_DECISIONS


def _is_abstain(decision: str) -> bool:
    up = decision.strip().upper()
    return up in ABSTAIN_DECISIONS or up.startswith("ABSTAIN") or up.startswith("ESCALATE")


def _resolve_field(inputs: dict[str, Any], field_path: str) -> tuple[bool, Any]:
    """Support flat keys and dotted nested keys."""
    if field_path in inputs:
        return True, inputs[field_path]
    current: Any = inputs
    for part in field_path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return False, None
    return True, current


def evaluate_predicate(pred: RulePredicate, inputs: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a single deterministic RulePredicate against inputs."""
    present, actual = _resolve_field(inputs, pred.field)

    if pred.op == "exists":
        expected_exists = True if pred.value is None else bool(pred.value)
        exists_now = present and actual is not None
        passed = exists_now == expected_exists
        return {
            "field": pred.field,
            "op": pred.op,
            "value": expected_exists,
            "actual": actual,
            "missing": False,
            "passed": passed,
            "margin": None,
        }

    if not present or actual is None:
        return {
            "field": pred.field,
            "op": pred.op,
            "value": pred.value,
            "actual": None,
            "missing": True,
            "passed": False,
            "margin": None,
        }

    op = pred.op
    target = pred.value
    passed = False
    margin: float | None = None

    if op == "eq":
        passed = actual == target
    elif op == "neq":
        passed = actual != target
    elif op in ("gt", "gte", "lt", "lte"):
        try:
            a_num = float(actual)
            t_num = float(target)
            margin = round(a_num - t_num, 6)
            if op == "gt":
                passed = a_num > t_num
            elif op == "gte":
                passed = a_num >= t_num
            elif op == "lt":
                passed = a_num < t_num
            elif op == "lte":
                passed = a_num <= t_num
        except (TypeError, ValueError):
            passed = False
    elif op == "in":
        try:
            passed = actual in target
        except TypeError:
            passed = False
    elif op == "contains":
        if isinstance(actual, (list, tuple, set)):
            passed = target in actual
        else:
            passed = str(target).lower() in str(actual).lower()
    elif op == "regex":
        passed = bool(re.search(str(target), str(actual), re.IGNORECASE))

    return {
        "field": pred.field,
        "op": op,
        "value": target,
        "actual": actual,
        "missing": False,
        "passed": passed,
        "margin": margin,
    }


def evaluate_graph(
    graph: DecisionGraph,
    inputs: dict[str, Any],
    certificate_report: CertificateReport | None = None,
    enforce_certificates: bool = True,
    falsification_report: FalsificationReport | None = None,
    enforce_falsification: bool = False,
) -> dict[str, Any]:
    """Deterministically execute a DecisionGraph on one input dictionary."""
    cert_map = certificate_report.by_node_id() if certificate_report is not None else {}
    fals_map = falsification_report.by_node_id() if falsification_report is not None else {}
    node_map: dict[str, DecisionNode] = {n.id: n for n in graph.nodes}
    ordered_ids = [n.id for n in graph.nodes]

    node_outcomes: dict[str, str] = {}
    node_traces: list[dict[str, Any]] = []
    visited: set[str] = set()

    if not ordered_ids:
        return {
            "decision": "ABSTAIN",
            "abstained": True,
            "node_outcomes": {},
            "node_traces": [],
            "failed_nodes": [],
            "owner_escalations": [],
        }

    idx = 0
    final_decision = "APPROVE"
    abstained = False
    failed_nodes: list[str] = []
    owner_escalations: list[str] = []
    has_explicit_routing = any(
        target in node_map
        for n in graph.nodes
        for target in (n.on_pass, n.on_fail, n.on_abstain)
    )

    while idx < len(ordered_ids):
        node_id = ordered_ids[idx]
        if node_id in visited:
            final_decision = "ABSTAIN"
            abstained = True
            break
        visited.add(node_id)
        node = node_map[node_id]

        # 1. Certificate guard: never silently guess on ABSTAIN/UNPROVEN nodes
        cert = cert_map.get(node.id)
        if enforce_certificates and cert is not None and cert.status != "PROVEN":
            node_outcomes[node.id] = "ABSTAIN"
            abstained = True
            final_decision = node.on_abstain or "ABSTAIN"
            owner_escalations.append(node.id)
            node_traces.append(
                {
                    "node_id": node.id,
                    "title": node.title,
                    "status": "ABSTAIN",
                    "reason": f"Certificate status is {cert.status}",
                    "predicates": [],
                    "routed_to": final_decision,
                }
            )
            if final_decision in node_map and final_decision not in visited:
                idx = ordered_ids.index(final_decision)
                continue
            break

        # 1b. Reviewer-2 Falsification guard: block KILLED_SLOP / ABSTAIN_NO_CONTRAST / ABSTAIN_CAUSAL_LEAP nodes
        verdict = fals_map.get(node.id)
        if enforce_falsification and verdict is not None and verdict.status != "SURVIVED":
            node_outcomes[node.id] = "ABSTAIN"
            abstained = True
            final_decision = node.on_abstain or "ABSTAIN"
            owner_escalations.append(node.id)
            node_traces.append(
                {
                    "node_id": node.id,
                    "title": node.title,
                    "status": "ABSTAIN",
                    "reason": (
                        f"Reviewer-2 falsifier blocked node ({verdict.status}, "
                        f"causal_bridge={verdict.causal_bridge_status}): "
                        f"{', '.join(verdict.slop_flags)}"
                    ),
                    "predicates": [],
                    "routed_to": final_decision,
                }
            )
            if final_decision in node_map and final_decision not in visited:
                idx = ordered_ids.index(final_decision)
                continue
            break

        # 2. Evaluate all predicates
        pred_results = [evaluate_predicate(p, inputs) for p in node.predicates]
        missing_preds = [r for r in pred_results if r["missing"]]

        if missing_preds:
            node_outcomes[node.id] = "ABSTAIN"
            abstained = True
            final_decision = node.on_abstain or "ABSTAIN"
            owner_escalations.append(node.id)
            node_traces.append(
                {
                    "node_id": node.id,
                    "title": node.title,
                    "status": "ABSTAIN",
                    "reason": f"Missing required fields: {[r['field'] for r in missing_preds]}",
                    "predicates": pred_results,
                    "routed_to": final_decision,
                }
            )
            if final_decision in node_map and final_decision not in visited:
                idx = ordered_ids.index(final_decision)
                continue
            break

        all_passed = all(r["passed"] for r in pred_results)

        # Owner-only gate with zero predicates
        if not node.predicates and node.owner_required:
            owner_approved = bool(inputs.get("owner_approved", False))
            if not owner_approved:
                node_outcomes[node.id] = "ABSTAIN"
                abstained = True
                final_decision = node.on_abstain or "ESCALATE_OWNER"
                owner_escalations.append(node.id)
                node_traces.append(
                    {
                        "node_id": node.id,
                        "title": node.title,
                        "status": "ABSTAIN",
                        "reason": "Owner approval required (owner_approved is not True).",
                        "predicates": [],
                        "routed_to": final_decision,
                    }
                )
                break
            all_passed = True

        if all_passed:
            if node.owner_required and not bool(inputs.get("owner_approved", False)):
                node_outcomes[node.id] = "ABSTAIN"
                abstained = True
                final_decision = node.on_abstain or "ESCALATE_OWNER"
                owner_escalations.append(node.id)
                node_traces.append(
                    {
                        "node_id": node.id,
                        "title": node.title,
                        "status": "ABSTAIN",
                        "reason": "Predicates passed but node requires explicit owner_approved=True.",
                        "predicates": pred_results,
                        "routed_to": final_decision,
                    }
                )
                break

            node_outcomes[node.id] = "PASS"
            target = node.on_pass
            node_traces.append(
                {
                    "node_id": node.id,
                    "title": node.title,
                    "status": "PASS",
                    "reason": "All predicates satisfied.",
                    "predicates": pred_results,
                    "routed_to": target,
                }
            )
            if target in node_map and target not in visited:
                idx = ordered_ids.index(target)
                continue
            final_decision = target
            if has_explicit_routing:
                break
            idx += 1
        else:
            node_outcomes[node.id] = "FAIL"
            failed_nodes.append(node.id)
            target = node.on_fail
            node_traces.append(
                {
                    "node_id": node.id,
                    "title": node.title,
                    "status": "FAIL",
                    "reason": (
                        "Failed predicates: "
                        + ", ".join(
                            f"{r['field']} {r['op']} {r['value']!r} (got {r['actual']!r})"
                            for r in pred_results
                            if not r["passed"]
                        )
                    ),
                    "predicates": pred_results,
                    "routed_to": target,
                }
            )
            if target in node_map and target not in visited:
                idx = ordered_ids.index(target)
                continue
            final_decision = target
            break

    if _is_abstain(final_decision):
        abstained = True

    return {
        "decision": final_decision,
        "abstained": abstained,
        "node_outcomes": node_outcomes,
        "node_traces": node_traces,
        "failed_nodes": failed_nodes,
        "owner_escalations": owner_escalations,
    }


def _find_distinguishing_cues(
    case: ReplayCase,
    all_cases: list[ReplayCase],
    matched_case_ids: set[str],
) -> list[dict[str, Any]]:
    """Identify input fields that separate this mismatched case from passing peers."""
    same_expected_peers = [
        c
        for c in all_cases
        if c.case_id != case.case_id
        and c.case_id in matched_case_ids
        and c.expected_decision == case.expected_decision
    ]
    other_expected_peers = [
        c
        for c in all_cases
        if c.case_id != case.case_id
        and c.expected_decision != case.expected_decision
    ]

    cues: list[dict[str, Any]] = []
    for key, val in sorted(case.inputs.items()):
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            same_vals = [
                float(p.inputs[key])
                for p in same_expected_peers
                if key in p.inputs
                and isinstance(p.inputs[key], (int, float))
                and not isinstance(p.inputs[key], bool)
            ]
            other_vals = [
                float(p.inputs[key])
                for p in other_expected_peers
                if key in p.inputs
                and isinstance(p.inputs[key], (int, float))
                and not isinstance(p.inputs[key], bool)
            ]
            if same_vals:
                min_s, max_s = min(same_vals), max(same_vals)
                if float(val) < min_s or float(val) > max_s:
                    cues.append(
                        {
                            "field": key,
                            "value": val,
                            "same_class_range": [min_s, max_s],
                            "other_class_range": [min(other_vals), max(other_vals)] if other_vals else None,
                            "signal": "boundary_outlier_for_expected_class",
                        }
                    )
        else:
            same_vals = {p.inputs.get(key) for p in same_expected_peers if key in p.inputs}
            if same_vals and val not in same_vals:
                cues.append(
                    {
                        "field": key,
                        "value": val,
                        "same_class_values": sorted(str(v) for v in same_vals),
                        "signal": "categorical_divergence",
                    }
                )
    return cues


def load_replay_cases(path: Path) -> list[ReplayCase]:
    """Load ReplayCase list from replay_cases.json."""
    raw = read_json(path)
    items = raw if isinstance(raw, list) else raw.get("cases", [])
    return [ReplayCase.from_dict(item) for item in items]


def run_replay(
    graph: DecisionGraph,
    replay_cases: list[ReplayCase],
    certificate_report: CertificateReport | None = None,
    enforce_certificates: bool = True,
    falsification_report: FalsificationReport | None = None,
    enforce_falsification: bool = False,
) -> ReplayReport:
    """Run blind shadow replay across all historical ReplayCases and build ReplayReport."""
    eval_results: list[tuple[ReplayCase, dict[str, Any]]] = []
    matched_ids: set[str] = set()

    for case in replay_cases:
        res = evaluate_graph(
            graph,
            case.inputs,
            certificate_report=certificate_report,
            enforce_certificates=enforce_certificates,
            falsification_report=falsification_report,
            enforce_falsification=enforce_falsification,
        )
        eval_results.append((case, res))
        if res["decision"] == case.expected_decision:
            matched_ids.add(case.case_id)

    diffs: list[ReplayDiff] = []
    tp = fp = tn = fn = 0
    abstained_count = 0

    for case, res in eval_results:
        predicted = res["decision"]
        expected = case.expected_decision
        matched = predicted == expected
        abstained = bool(res["abstained"])
        if abstained:
            abstained_count += 1

        # Binary positive/negative classification metrics on non-abstained predictions
        if not abstained:
            pred_pos = _is_positive(predicted)
            exp_pos = _is_positive(expected)
            if pred_pos and exp_pos:
                tp += 1
            elif pred_pos and not exp_pos:
                fp += 1
            elif not pred_pos and not exp_pos:
                tn += 1
            else:
                fn += 1

        # Build Actionable Side Information (ASI) on mismatches (and concise trace on matches)
        actionable_trace: dict[str, Any] = {}
        if not matched:
            failing_predicates = []
            passing_predicates = []
            for nt in res["node_traces"]:
                for pr in nt.get("predicates", []):
                    entry = {"node_id": nt["node_id"], **pr}
                    if pr["passed"]:
                        passing_predicates.append(entry)
                    else:
                        failing_predicates.append(entry)

            distinguishing = _find_distinguishing_cues(case, replay_cases, matched_ids)
            actionable_trace = {
                "inputs": dict(case.inputs),
                "predicted": predicted,
                "expected": expected,
                "error_type": (
                    "false_positive"
                    if (_is_positive(predicted) and not _is_positive(expected))
                    else "false_negative"
                    if (not _is_positive(predicted) and _is_positive(expected))
                    else "routing_mismatch"
                ),
                "node_traces": res["node_traces"],
                "failing_predicates": failing_predicates,
                "passing_predicates": passing_predicates,
                "distinguishing_cues": distinguishing,
                "notes": case.notes,
            }
        else:
            actionable_trace = {
                "status": "matched",
                "node_outcomes": res["node_outcomes"],
            }

        diffs.append(
            ReplayDiff(
                case_id=case.case_id,
                predicted=predicted,
                expected=expected,
                matched=matched,
                abstained=abstained,
                failed_nodes=list(res["failed_nodes"]),
                actionable_trace=actionable_trace,
            )
        )

    total = len(replay_cases)
    matched_count = len(matched_ids)
    accuracy = round(matched_count / total, 4) if total else 0.0
    precision = round(tp / (tp + fp), 4) if (tp + fp) else (1.0 if total and fp == 0 else 0.0)
    false_positive_rate = round(fp / (fp + tn), 4) if (fp + tn) else 0.0
    abstention_rate = round(abstained_count / total, 4) if total else 0.0
    coverage = round((total - abstained_count) / total, 4) if total else 0.0

    return ReplayReport(
        case_id=graph.case_id,
        total_cases=total,
        matched_count=matched_count,
        abstained_count=abstained_count,
        accuracy=accuracy,
        precision=precision,
        false_positive_rate=false_positive_rate,
        abstention_rate=abstention_rate,
        coverage=coverage,
        diffs=diffs,
    )


def save_replay_report(report: ReplayReport, out_path: Path) -> Path:
    """Persist replay_report.json to disk."""
    return write_json(out_path, report.to_dict())
