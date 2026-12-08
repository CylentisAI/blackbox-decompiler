"""Cross-Reference ('Xref') and Contradiction Detection Engine.

Links cues -> observations -> decision_nodes -> outcomes (win/loss/revision)
and detects actor/rule contradictions plus orphan decision nodes.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from engine.schema import (
    Contradiction,
    DecisionGraph,
    Observation,
    XrefReport,
    write_json,
)


def _normalize_cue(cue: str) -> str:
    return cue.strip().lower()


def build_xref(graph: DecisionGraph) -> XrefReport:
    """Build deterministic Xref index and detect contradictions."""
    obs_by_id: dict[str, Observation] = {o.id: o for o in graph.observations}

    cue_to_obs: dict[str, list[str]] = defaultdict(list)
    cue_to_nodes: dict[str, list[str]] = defaultdict(list)
    cue_outcomes: dict[str, dict[str, int]] = defaultdict(
        lambda: {"win": 0, "loss": 0, "neutral": 0, "revision": 0, "total": 0}
    )

    for obs in graph.observations:
        cue_key = _normalize_cue(obs.cue)
        if not cue_key:
            continue
        cue_to_obs[cue_key].append(obs.id)
        cue_outcomes[cue_key][obs.polarity] += 1
        cue_outcomes[cue_key]["total"] += 1

    decision_support_counts: dict[str, int] = {}
    node_cues: dict[str, set[str]] = {}
    for node in graph.nodes:
        resolved_obs = [obs_by_id[eid] for eid in node.evidence_ids if eid in obs_by_id]
        decision_support_counts[node.id] = len(resolved_obs)
        cues_set = {_normalize_cue(c) for c in node.cues if c.strip()}
        for obs in resolved_obs:
            if obs.cue.strip():
                cues_set.add(_normalize_cue(obs.cue))
        node_cues[node.id] = cues_set
        for cue_key in sorted(cues_set):
            if node.id not in cue_to_nodes[cue_key]:
                cue_to_nodes[cue_key].append(node.id)

    cue_frequencies = {
        cue: len(ids) for cue, ids in sorted(cue_to_obs.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    }

    # Compute outcome lift per cue vs corpus baseline win rate
    total_decisive = sum(1 for o in graph.observations if o.polarity in ("win", "loss"))
    total_wins = sum(1 for o in graph.observations if o.polarity == "win")
    baseline_win_rate = (total_wins / total_decisive) if total_decisive else 0.0

    outcome_lift: dict[str, dict[str, Any]] = {}
    for cue, counts in sorted(cue_outcomes.items()):
        decisive = counts["win"] + counts["loss"]
        win_rate = (counts["win"] / decisive) if decisive else None
        lift = round(win_rate - baseline_win_rate, 4) if win_rate is not None else None
        outcome_lift[cue] = {
            "total": counts["total"],
            "win": counts["win"],
            "loss": counts["loss"],
            "revision": counts["revision"],
            "neutral": counts["neutral"],
            "win_rate": None if win_rate is None else round(win_rate, 4),
            "baseline_win_rate": round(baseline_win_rate, 4),
            "lift": lift,
        }

    contradictions: list[Contradiction] = []
    c_index = 0

    # 1. Detect actor/polarity conflicts on the SAME cue
    for cue, obs_ids in sorted(cue_to_obs.items()):
        obs_list = [obs_by_id[oid] for oid in obs_ids]
        win_obs = [o for o in obs_list if o.polarity == "win"]
        loss_obs = [o for o in obs_list if o.polarity == "loss"]
        if win_obs and loss_obs:
            win_actors = sorted({o.actor for o in win_obs})
            loss_actors = sorted({o.actor for o in loss_obs})
            all_actors = sorted(set(win_actors) | set(loss_actors))
            related_nodes = sorted(cue_to_nodes.get(cue, []))
            # Distinguish multi-actor conflict vs single-actor inconsistency
            is_multi_actor = len(all_actors) > 1
            c_index += 1
            contradictions.append(
                Contradiction(
                    id=f"xref_conflict_{c_index:03d}",
                    kind="actor_conflict" if is_multi_actor else "cue_polarity_conflict",
                    severity="high" if is_multi_actor else "medium",
                    cue=cue,
                    node_ids=related_nodes,
                    observation_ids=[o.id for o in win_obs + loss_obs],
                    actors=all_actors,
                    summary=(
                        f"Cue '{cue}' maps to conflicting outcomes: "
                        f"{len(win_obs)} win ({', '.join(win_actors)}) vs "
                        f"{len(loss_obs)} loss ({', '.join(loss_actors)})."
                    ),
                    details={
                        "win_outcomes": sorted({o.outcome for o in win_obs}),
                        "loss_outcomes": sorted({o.outcome for o in loss_obs}),
                        "win_actors": win_actors,
                        "loss_actors": loss_actors,
                    },
                )
            )

    # 2. Detect orphan decisions (0 resolved supporting observations)
    for node in graph.nodes:
        if decision_support_counts.get(node.id, 0) == 0:
            c_index += 1
            contradictions.append(
                Contradiction(
                    id=f"xref_orphan_{c_index:03d}",
                    kind="orphan_decision",
                    severity="high",
                    cue=",".join(node.cues) or node.id,
                    node_ids=[node.id],
                    observation_ids=[],
                    actors=[],
                    summary=(
                        f"DecisionNode '{node.id}' ({node.title}) has 0 resolved "
                        f"supporting observations."
                    ),
                    details={"declared_evidence_ids": list(node.evidence_ids)},
                )
            )

    # 3. Detect documented rule contradicting historical outcomes
    # If a node cites multiple observations that share a cue and ALL cited observations are revisions
    # or conflicting without an explicit owner gate, flag it if not already captured above.
    flagged_pairs = {
        (c.cue, nid) for c in contradictions for nid in c.node_ids
    }
    for node in graph.nodes:
        cited = [obs_by_id[eid] for eid in node.evidence_ids if eid in obs_by_id]
        if not cited:
            continue
        rev_obs = [o for o in cited if o.polarity == "revision"]
        win_obs = [o for o in cited if o.polarity == "win"]
        if rev_obs and win_obs and not node.owner_required:
            cue = _normalize_cue(rev_obs[0].cue) or node.id
            if (cue, node.id) not in flagged_pairs:
                c_index += 1
                contradictions.append(
                    Contradiction(
                        id=f"xref_rule_rev_{c_index:03d}",
                        kind="rule_revision_conflict",
                        severity="medium",
                        cue=cue,
                        node_ids=[node.id],
                        observation_ids=[o.id for o in rev_obs + win_obs],
                        actors=sorted({o.actor for o in rev_obs + win_obs}),
                        summary=(
                            f"DecisionNode '{node.id}' mixes approved observations with "
                            f"{len(rev_obs)} human revision(s) without an owner gate."
                        ),
                        details={
                            "revision_ids": [o.id for o in rev_obs],
                            "win_ids": [o.id for o in win_obs],
                        },
                    )
                )

    return XrefReport(
        case_id=graph.case_id,
        cue_frequencies=cue_frequencies,
        decision_support_counts=decision_support_counts,
        outcome_lift=outcome_lift,
        cue_to_observations={k: list(v) for k, v in sorted(cue_to_obs.items())},
        cue_to_nodes={k: list(v) for k, v in sorted(cue_to_nodes.items())},
        contradictions=contradictions,
    )


def save_xref_report(report: XrefReport, out_path: Path) -> Path:
    """Persist xref_report.json to disk."""
    return write_json(out_path, report.to_dict())
