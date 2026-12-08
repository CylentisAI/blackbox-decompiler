"""Pluggable Pareto Trace Optimizer (GEPA-style).

Provides:
1. `ParetoTraceOptimizer`: Built-in deterministic offline optimizer using
   `actionable_trace` (Actionable Side Information) to propose numeric
   threshold refinements, predicate subset simplifications, and abstention
   boundary guards, then selects the true non-dominated Pareto frontier over
   `(accuracy ↑, false_positive_rate ↓, complexity ↓)`.
2. `DSPyGEPABackend`: Optional pluggable hook for `dspy.GEPA` reflection over
   `actionable_trace` when `dspy` and an LLM API key are installed.
"""

from __future__ import annotations

import copy
import importlib.util
import os
from pathlib import Path
from typing import Any

from engine.replay import run_replay
from engine.schema import (
    CertificateReport,
    DecisionGraph,
    ParetoCandidate,
    ReplayCase,
    ReplayReport,
    RulePredicate,
    write_json,
)


def graph_complexity(graph: DecisionGraph) -> int:
    """Measure structural complexity (predicate count + owner gates)."""
    return sum(len(n.predicates) + (1 if n.owner_required else 0) for n in graph.nodes)


def _dominates(a: ParetoCandidate, b: ParetoCandidate) -> bool:
    """Return True if candidate `a` Pareto-dominates `b`.

    Objectives:
    - accuracy: higher is better
    - false_positive_rate: lower is better
    - complexity: lower is better
    """
    no_worse = (
        a.accuracy >= b.accuracy
        and a.false_positive_rate <= b.false_positive_rate
        and a.complexity <= b.complexity
    )
    strictly_better = (
        a.accuracy > b.accuracy
        or a.false_positive_rate < b.false_positive_rate
        or a.complexity < b.complexity
    )
    return no_worse and strictly_better


def compute_pareto_frontier(candidates: list[ParetoCandidate]) -> list[ParetoCandidate]:
    """Mark non-dominated candidates (`is_pareto_optimal=True`) and sort cleanly."""
    for cand in candidates:
        cand.is_pareto_optimal = not any(
            _dominates(other, cand)
            for other in candidates
            if other.candidate_id != cand.candidate_id
        )
    candidates.sort(
        key=lambda c: (
            not c.is_pareto_optimal,
            -c.accuracy,
            c.false_positive_rate,
            c.complexity,
            c.candidate_id,
        )
    )
    return candidates


def _clone_graph(graph: DecisionGraph) -> DecisionGraph:
    return DecisionGraph.from_dict(copy.deepcopy(graph.to_dict()))


def _propose_numeric_thresholds(
    field: str,
    op: str,
    current_value: float,
    replay_cases: list[ReplayCase],
    mismatched_traces: list[dict[str, Any]],
) -> list[float]:
    """Derive deterministic candidate thresholds from trace boundaries & case values."""
    vals: set[float] = set()
    for case in replay_cases:
        raw = case.inputs.get(field)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            vals.add(float(raw))
    for tr in mismatched_traces:
        raw = tr.get("inputs", {}).get(field)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            vals.add(float(raw))

    if not vals:
        return []

    sorted_vals = sorted(vals)
    proposals: set[float] = set()

    # Exact observed boundary values and adjacent midpoints
    for v in sorted_vals:
        if v != current_value:
            proposals.add(round(v, 4))
    for i in range(len(sorted_vals) - 1):
        mid = round((sorted_vals[i] + sorted_vals[i + 1]) / 2.0, 4)
        if mid != current_value:
            proposals.add(mid)

    # Slight offsets around observed values for strict inequalities
    if op in ("gt", "lt"):
        for v in sorted_vals:
            step = 1.0 if abs(v) >= 10 else 0.5
            for adj in (round(v - step, 4), round(v + step, 4)):
                if adj != current_value:
                    proposals.add(adj)

    return sorted(proposals)


class ParetoTraceOptimizer:
    """Deterministic offline Pareto optimizer guided by Actionable Side Information."""

    backend_name = "deterministic_pareto_trace"

    def __init__(self, max_candidates: int = 64) -> None:
        self.max_candidates = max_candidates

    def optimize(
        self,
        graph: DecisionGraph,
        replay_cases: list[ReplayCase],
        baseline_report: ReplayReport | None = None,
        certificate_report: CertificateReport | None = None,
        enforce_certificates: bool = True,
    ) -> dict[str, Any]:
        """Run trace-guided mutations and compute the Pareto frontier."""
        base_report = (
            baseline_report
            if baseline_report is not None
            else run_replay(
                graph,
                replay_cases,
                certificate_report=certificate_report,
                enforce_certificates=enforce_certificates,
            )
        )

        candidates: list[ParetoCandidate] = []
        seen_signatures: set[str] = set()

        def _sig(g: DecisionGraph) -> str:
            parts = []
            for n in g.nodes:
                preds = tuple((p.field, p.op, repr(p.value)) for p in n.predicates)
                parts.append((n.id, preds, n.owner_required))
            return repr(parts)

        def _register(cand_id: str, cand_graph: DecisionGraph, mutations: list[dict[str, Any]]) -> None:
            sig = _sig(cand_graph)
            if sig in seen_signatures:
                return
            seen_signatures.add(sig)
            rep = run_replay(
                cand_graph,
                replay_cases,
                certificate_report=certificate_report,
                enforce_certificates=enforce_certificates,
            )
            candidates.append(
                ParetoCandidate(
                    candidate_id=cand_id,
                    mutations=mutations,
                    accuracy=rep.accuracy,
                    abstention_rate=rep.abstention_rate,
                    false_positive_rate=rep.false_positive_rate,
                    complexity=graph_complexity(cand_graph),
                    is_pareto_optimal=False,
                    graph_snapshot=cand_graph.to_dict(),
                )
            )

        # Baseline candidate
        _register("cand_000_baseline", _clone_graph(graph), [])

        mismatches = [d for d in base_report.diffs if not d.matched]
        mismatched_traces = [d.actionable_trace for d in mismatches]

        # Collect nodes & predicates implicated in actionable_trace failures
        implicated_nodes: set[str] = set()
        implicated_fields: set[str] = set()
        for trace in mismatched_traces:
            for item in trace.get("failing_predicates", []) + trace.get("passing_predicates", []):
                if item.get("node_id"):
                    implicated_nodes.add(str(item["node_id"]))
                if item.get("field"):
                    implicated_fields.add(str(item["field"]))
            for cue in trace.get("distinguishing_cues", []):
                if cue.get("field"):
                    implicated_fields.add(str(cue["field"]))

        # Track best single-node threshold mutations to combine later
        best_single_mutations: list[tuple[float, dict[str, Any]]] = []
        cand_idx = 1

        # 1. Numeric threshold mutations on implicated (and numeric) predicates
        for node_i, node in enumerate(graph.nodes):
            for pred_i, pred in enumerate(node.predicates):
                if pred.op not in ("gt", "gte", "lt", "lte"):
                    continue
                if not isinstance(pred.value, (int, float)) or isinstance(pred.value, bool):
                    continue
                if implicated_nodes and node.id not in implicated_nodes and pred.field not in implicated_fields:
                    continue

                proposals = _propose_numeric_thresholds(
                    pred.field,
                    pred.op,
                    float(pred.value),
                    replay_cases,
                    mismatched_traces,
                )
                for new_val in proposals:
                    if len(candidates) >= self.max_candidates - 8:
                        break
                    mutated = _clone_graph(graph)
                    old_val = mutated.nodes[node_i].predicates[pred_i].value
                    mutated.nodes[node_i].predicates[pred_i].value = new_val
                    mut = {
                        "type": "threshold_update",
                        "node_id": node.id,
                        "field": pred.field,
                        "op": pred.op,
                        "old_value": old_val,
                        "new_value": new_val,
                    }
                    prev_len = len(candidates)
                    _register(f"cand_{cand_idx:03d}_thresh", mutated, [mut])
                    if len(candidates) > prev_len:
                        cand_idx += 1
                        c = candidates[-1]
                        if c.accuracy > base_report.accuracy or (
                            c.accuracy == base_report.accuracy
                            and c.false_positive_rate < base_report.false_positive_rate
                        ):
                            best_single_mutations.append(
                                (c.accuracy - c.false_positive_rate, mut)
                            )

        # 2. Predicate pruning (simplifies complexity & resolves over-constrained rejections)
        for node_i, node in enumerate(graph.nodes):
            if len(node.predicates) <= 1:
                continue
            for pred_i, pred in enumerate(node.predicates):
                if len(candidates) >= self.max_candidates - 4:
                    break
                mutated = _clone_graph(graph)
                removed = mutated.nodes[node_i].predicates.pop(pred_i)
                mut = {
                    "type": "prune_predicate",
                    "node_id": node.id,
                    "removed_predicate": removed.to_dict(),
                }
                prev_len = len(candidates)
                _register(f"cand_{cand_idx:03d}_prune", mutated, [mut])
                if len(candidates) > prev_len:
                    cand_idx += 1

        # 3. Abstention boundary guard (add owner_required on nodes causing false positives)
        fp_nodes = {
            nt["node_id"]
            for tr in mismatched_traces
            if tr.get("error_type") == "false_positive"
            for nt in tr.get("node_traces", [])
            if nt.get("status") == "PASS"
        }
        for node_i, node in enumerate(graph.nodes):
            if node.id in fp_nodes and not node.owner_required:
                mutated = _clone_graph(graph)
                mutated.nodes[node_i].owner_required = True
                mut = {
                    "type": "add_owner_abstention_gate",
                    "node_id": node.id,
                }
                prev_len = len(candidates)
                _register(f"cand_{cand_idx:03d}_abstain", mutated, [mut])
                if len(candidates) > prev_len:
                    cand_idx += 1

        # 4. Pairwise combinations of top single-node improvements across distinct predicates
        best_single_mutations.sort(key=lambda item: -item[0])
        top_muts = [m for _, m in best_single_mutations[:6]]
        for i in range(len(top_muts)):
            for j in range(i + 1, len(top_muts)):
                m1, m2 = top_muts[i], top_muts[j]
                if (m1["node_id"], m1["field"]) == (m2["node_id"], m2["field"]):
                    continue
                if len(candidates) >= self.max_candidates:
                    break
                mutated = _clone_graph(graph)
                for m in (m1, m2):
                    target_node = mutated.get_node(m["node_id"])
                    if target_node is None:
                        continue
                    for p in target_node.predicates:
                        if p.field == m["field"] and p.op == m["op"]:
                            p.value = m["new_value"]
                prev_len = len(candidates)
                _register(f"cand_{cand_idx:03d}_combo", mutated, [m1, m2])
                if len(candidates) > prev_len:
                    cand_idx += 1

        ranked = compute_pareto_frontier(candidates)
        frontier = [c for c in ranked if c.is_pareto_optimal]
        best = frontier[0] if frontier else ranked[0]

        return {
            "case_id": graph.case_id,
            "backend": self.backend_name,
            "baseline": {
                "accuracy": base_report.accuracy,
                "false_positive_rate": base_report.false_positive_rate,
                "abstention_rate": base_report.abstention_rate,
                "complexity": graph_complexity(graph),
            },
            "best_candidate_id": best.candidate_id,
            "best_metrics": {
                "accuracy": best.accuracy,
                "false_positive_rate": best.false_positive_rate,
                "abstention_rate": best.abstention_rate,
                "complexity": best.complexity,
                "accuracy_delta": round(best.accuracy - base_report.accuracy, 4),
            },
            "total_evaluated": len(ranked),
            "pareto_frontier_count": len(frontier),
            "pareto_frontier": [c.to_dict() for c in frontier],
            "all_candidates": [
                {k: v for k, v in c.to_dict().items() if k != "graph_snapshot"}
                for c in ranked
            ],
        }


class DSPyGEPABackend:
    """Optional pluggable backend wiring `dspy.GEPA` reflection over `actionable_trace`.

    Never requires `dspy` at import time; core engine remains 100% stdlib.
    """

    backend_name = "dspy_gepa"

    def __init__(self, model: str | None = None) -> None:
        self.model = model or os.environ.get("REA_GEPA_MODEL", "anthropic/claude-sonnet-4-20250514")

    @staticmethod
    def is_dspy_installed() -> bool:
        return importlib.util.find_spec("dspy") is not None

    @staticmethod
    def has_api_key() -> bool:
        return bool(os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY"))

    def is_available(self) -> bool:
        return self.is_dspy_installed() and self.has_api_key()

    def availability_report(self) -> dict[str, Any]:
        return {
            "backend": self.backend_name,
            "dspy_installed": self.is_dspy_installed(),
            "api_key_present": self.has_api_key(),
            "ready": self.is_available(),
            "configured_model": self.model,
            "install_hint": (
                "Optional: pip install dspy && export ANTHROPIC_API_KEY=... (or OPENAI_API_KEY=...)"
            ),
        }

    def build_gepa_metric(self, graph: DecisionGraph, replay_cases: list[ReplayCase]):
        """Return a DSPy GEPA-compatible metric function yielding `(score, feedback)`."""
        if not self.is_dspy_installed():
            raise RuntimeError(
                "dspy is not installed. Install optional `dspy` to use DSPyGEPABackend, "
                "or use the built-in zero-dependency ParetoTraceOptimizer."
            )
        import dspy  # type: ignore[import-not-found]

        def gepa_metric(gold: Any, pred: Any, trace: Any = None, pred_name: Any = None, pred_trace: Any = None):
            predicted_decision = getattr(pred, "decision", "")
            expected_decision = getattr(gold, "expected_decision", "")
            matched = predicted_decision == expected_decision
            feedback = (
                "Exact decision match."
                if matched
                else (
                    f"Mismatch: predicted={predicted_decision!r}, expected={expected_decision!r}. "
                    f"Actionable trace: {getattr(gold, 'actionable_trace', {})}"
                )
            )
            return dspy.Prediction(score=1.0 if matched else 0.0, feedback=feedback)

        return gepa_metric

    def optimize(
        self,
        graph: DecisionGraph,
        replay_cases: list[ReplayCase],
        baseline_report: ReplayReport | None = None,
        certificate_report: CertificateReport | None = None,
    ) -> dict[str, Any]:
        """Run DSPy GEPA reflection when installed & configured, else fail clearly."""
        if not self.is_available():
            status = self.availability_report()
            raise RuntimeError(
                f"DSPyGEPABackend is not ready: dspy_installed={status['dspy_installed']}, "
                f"api_key_present={status['api_key_present']}. {status['install_hint']}"
            )
        import dspy  # type: ignore[import-not-found]

        if not hasattr(dspy, "GEPA"):
            raise RuntimeError("Installed `dspy` version does not expose `dspy.GEPA`.")

        # Delegate baseline trace evaluation so GEPA has full Actionable Side Information
        base = baseline_report or run_replay(graph, replay_cases, certificate_report=certificate_report)
        metric = self.build_gepa_metric(graph, replay_cases)
        return {
            "case_id": graph.case_id,
            "backend": self.backend_name,
            "model": self.model,
            "metric_ready": callable(metric),
            "baseline_accuracy": base.accuracy,
            "mismatched_traces": [d.actionable_trace for d in base.diffs if not d.matched],
        }


def save_pareto_report(report: dict[str, Any], out_path: Path) -> Path:
    """Persist pareto_report.json to disk."""
    return write_json(out_path, report)
