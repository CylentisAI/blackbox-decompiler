"""Stage 3.5 — Adversarial Falsifier ('Reviewer-2 Slop Killer').

Kills tourist-level 'AI slop' claims before they can be compiled into production
evaluators or skills by enforcing 4 mechanical + epistemic falsification checks:

1. Generality / Brochure-Slop Kill (`KILLED_SLOP`):
   Detects generic platitudes that would still sound true if the company,
   vertical, or paper name were swapped out, vacuous counterexamples, and
   cosmetic / math-theatre claims whose ablation delta is negligible.
2. Differential Contrast Check (`ABSTAIN_NO_CONTRAST`):
   Verifies that the evidence base contains real differential contrast
   (survivor vs corpse, before vs after revision, high-rating vs complaint leak,
   or with-component vs without-component ablation) rather than one-sided
   brochure cheerleading.
3. Confounder & Survivorship Audit:
   Flags survivorship bias risks (e.g., citing only active winners with zero
   inactive/negative controls) and rewards explicit `confounder_check` clauses.
4. Slop-Kill Ledger:
   Emits a transparent ledger of every killed or downgraded hypothesis alongside
   its flags, reasons, and concrete remediation steps.
"""

from __future__ import annotations

import copy
from pathlib import Path
import re
from typing import Any

from engine.schema import (
    DecisionGraph,
    DecisionNode,
    FalsificationReport,
    FalsificationVerdict,
    Observation,
    write_json,
)

SLOP_PLATITUDE_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("brochure_value_prop", re.compile(r"\bclear\s+value\s+proposition\b", re.IGNORECASE)),
    ("brochure_strong_brand", re.compile(r"\bstrong\s+(?:brand|positioning|messaging|presence)\b", re.IGNORECASE)),
    ("brochure_high_quality", re.compile(r"\b(?:high[- ]quality|world[- ]class|best[- ]in[- ]class|top[- ]tier)\b", re.IGNORECASE)),
    ("brochure_best_practices", re.compile(r"\bbest\s+practices?\b", re.IGNORECASE)),
    ("brochure_seamless", re.compile(r"\b(?:seamless|frictionless|user[- ]friendly)\s+(?:experience|journey|ux|interface)\b", re.IGNORECASE)),
    ("brochure_customer_centric", re.compile(r"\bcustomer[- ]centric\b", re.IGNORECASE)),
    ("brochure_streamline_ops", re.compile(r"\bstreamlin(?:e|es|ing)\s+(?:operations?|workflows?|processes?)\b", re.IGNORECASE)),
    ("brochure_leverages_ai", re.compile(r"\bleverag(?:e|es|ing)\s+(?:ai|artificial\s+intelligence|cutting[- ]edge|modern)\b", re.IGNORECASE)),
    ("brochure_drives_growth", re.compile(r"\bdriv(?:e|es|ing)\s+(?:growth|value|engagement|roi|success)\b", re.IGNORECASE)),
    ("brochure_holistic", re.compile(r"\b(?:holistic\s+approach|innovative\s+solution|end[- ]to[- ]end\s+solution|transformative)\b", re.IGNORECASE)),
    ("brochure_empower", re.compile(r"\bempower(?:s|ing)?\s+(?:teams?|users?|customers?|businesses?)\b", re.IGNORECASE)),
    ("brochure_synergy", re.compile(r"\b(?:synerg(?:y|ies)|actionable\s+insights?|game[- ]changer)\b", re.IGNORECASE)),
    ("academic_handwave", re.compile(r"\b(?:novel\s+framework|principled\s+formulation|state[- ]of[- ]the[- ]art\s+performance)\b", re.IGNORECASE)),
]

VACUOUS_COUNTEREXAMPLE_RE = re.compile(
    r"^\s*(?:n/?a|none|tbd|todo|if\s+it\s+(?:fails|doesn'?t\s+work)|"
    r"reject\s+(?:bad|poor|weak)\s+(?:results?|quality|performance)|"
    r"otherwise\s+(?:reject|fail))\s*\.?\s*$",
    re.IGNORECASE,
)

QUANTITATIVE_ANCHOR_RE = re.compile(
    r"(\$\s?\d|\d+(?:\.\d+)?\s*(?:%|d\b|days?|hrs?|hours?|mins?|min\b|s\b|sec|seconds?|k\b|m\b|x\b|pts?|pp\b|fields?|links?|ctas?|stars?)|"
    r"<=|>=|<|>|\bzero\b|\b0\b|\b1\b|\b2\b|\b3\b|\b4\b|\b5\b)",
    re.IGNORECASE,
)

THEATRE_CUES: frozenset[str] = frozenset(
    {"ablation_negligible_theatre", "cosmetic_module", "slop_claim", "unverified_math_theatre"}
)


def _detect_slop_hits(text: str) -> list[str]:
    hits: list[str] = []
    for label, pattern in SLOP_PLATITUDE_PATTERNS:
        if pattern.search(text):
            hits.append(label)
    return hits


def _has_concrete_anchor(node: DecisionNode) -> bool:
    """Return True if node declares concrete quantitative/domain anchors beyond generic phrasing."""
    if any(p.op in ("gt", "gte", "lt", "lte", "in", "regex") for p in node.predicates):
        return True
    if any(p.op in ("eq", "neq", "contains") and p.value not in (None, "", True) for p in node.predicates):
        return True
    combined = f"{node.obligation} {node.counterexample_check}"
    return bool(QUANTITATIVE_ANCHOR_RE.search(combined))


def _assess_differential_contrast(
    node: DecisionNode,
    cited_obs: list[Observation],
    all_obs: list[Observation],
) -> tuple[bool, str, bool]:
    """Check whether cited artifacts or corpus supply genuine contrastive evidence.

    Returns `(has_contrast, summary, survivorship_warning)`.
    """
    if not cited_obs:
        return False, "0 cited observations resolved.", True

    cited_artifact_ids = {o.artifact_id for o in cited_obs}
    artifact_obs = [o for o in all_obs if o.artifact_id in cited_artifact_ids]

    cited_polarities = {o.polarity for o in cited_obs}
    artifact_polarities = {o.polarity for o in artifact_obs}
    corpus_polarities = {o.polarity for o in all_obs}

    # Revision diffs (before vs after expert edit / limitation / assumption break) are inherently contrastive
    if "revision" in cited_polarities or "revision" in artifact_polarities:
        rev_count = sum(1 for o in artifact_obs if o.polarity == "revision")
        return (
            True,
            f"Before/after differential contrast verified ({rev_count} revision diff observation(s)).",
            False,
        )

    # Local artifact has BOTH positive (win) AND negative (loss) observations
    if "win" in artifact_polarities and "loss" in artifact_polarities:
        w = sum(1 for o in artifact_obs if o.polarity == "win")
        l = sum(1 for o in artifact_obs if o.polarity == "loss")
        return (
            True,
            f"Local differential contrast verified in cited artifact(s): {w} win vs {l} loss.",
            False,
        )

    # Corpus-level contrast across peer artifacts (e.g., paid zero-nav win pages vs organic leaky loss pages)
    if "win" in corpus_polarities and "loss" in corpus_polarities:
        w = sum(1 for o in all_obs if o.polarity == "win")
        l = sum(1 for o in all_obs if o.polarity == "loss")
        survivorship_warn = "loss" not in artifact_polarities
        return (
            True,
            f"Corpus-level contrast verified across peer artifacts ({w} win vs {l} loss).",
            survivorship_warn,
        )

    # Single-polarity corpus (zero losses, zero revisions anywhere!) -> no differential contrast!
    return (
        False,
        f"Zero differential contrast: corpus contains only polarities {sorted(corpus_polarities)} "
        f"(no negative controls, failed runs, ablations, or before/after edits).",
        True,
    )


def falsify_graph(graph: DecisionGraph) -> FalsificationReport:
    """Run Reviewer-2 Adversarial Falsification across every DecisionNode."""
    obs_by_id = {o.id: o for o in graph.observations}
    verdicts: list[FalsificationVerdict] = []
    ledger: list[dict[str, Any]] = []

    for node in graph.nodes:
        slop_flags: list[str] = []
        reasons: list[str] = []

        cited_obs = [obs_by_id[eid] for eid in node.evidence_ids if eid in obs_by_id]
        text_surface = " ".join([node.title, node.question, node.obligation])
        slop_hits = _detect_slop_hits(text_surface)
        has_anchor = _has_concrete_anchor(node)

        # Check 1: Generality / Brochure Slop Kill
        if slop_hits:
            slop_flags.extend(slop_hits)
            reasons.append(
                f"Detected generic brochure/slop phrasing: {', '.join(slop_hits)}."
            )

        vacuous_ce = (
            not node.counterexample_check
            or len(node.counterexample_check.strip()) < 20
            or bool(VACUOUS_COUNTEREXAMPLE_RE.match(node.counterexample_check))
        )
        if vacuous_ce:
            slop_flags.append("vacuous_counterexample")
            reasons.append(
                "Counterexample check is missing, too short (<20 chars), or non-falsifiable."
            )

        # Check cosmetic / math-theatre ablation claims
        cited_cues = {o.cue.strip().lower() for o in cited_obs}
        only_theatre = bool(cited_obs) and all(
            (o.cue.strip().lower() in THEATRE_CUES or o.polarity == "loss") for o in cited_obs
        ) and bool(cited_cues & THEATRE_CUES)
        if only_theatre:
            slop_flags.append("ablation_negligible_theatre")
            reasons.append(
                "Cited evidence shows negligible ablation delta / cosmetic math theatre (no load-bearing lift)."
            )

        # Check 2: Differential Contrast
        has_contrast, contrast_summary, survivorship_warn = _assess_differential_contrast(
            node, cited_obs, graph.observations
        )
        if not has_contrast:
            slop_flags.append("zero_differential_contrast")
            reasons.append(contrast_summary)

        # Check 3: Confounder & Survivorship Awareness
        has_confounder = bool(node.confounder_check and len(node.confounder_check.strip()) >= 15)
        if survivorship_warn and not has_confounder:
            confounder_status = "survivorship_warning"
            reasons.append(
                "Advisory: cited artifact lacks local negative controls; add `confounder_check` to guard against survivorship bias."
            )
        elif has_confounder:
            confounder_status = "explicitly_checked"
        else:
            confounder_status = "locally_controlled"

        # Compute generality risk & specificity score
        risk = 0.0
        risk += min(0.65, 0.30 * len(slop_hits))
        if not has_anchor:
            risk += 0.25
            slop_flags.append("missing_quantitative_or_domain_anchor")
        if vacuous_ce:
            risk += 0.30
        if only_theatre:
            risk += 0.50
        if not has_contrast:
            risk += 0.25
        generality_risk = round(min(1.0, risk), 3)
        specificity_score = round(max(0.0, 1.0 - generality_risk), 3)

        # Final Reviewer-2 Verdict
        killed_by_slop = (
            only_theatre
            or len(slop_hits) >= 2
            or (len(slop_hits) >= 1 and not has_anchor)
            or (vacuous_ce and not has_anchor)
        )

        if killed_by_slop:
            status = "KILLED_SLOP"
            remediation = (
                "Delete brochure platitudes or cosmetic modules. Replace with a concrete "
                "quantitative/structural predicate grounded in contrastive Win-vs-Loss or Ablation evidence."
            )
        elif not has_contrast:
            status = "ABSTAIN_NO_CONTRAST"
            remediation = (
                "Add negative controls, retired/failed examples, before/after expert edits, "
                "or ablation removals to prove this cue is causally load-bearing."
            )
        else:
            status = "SURVIVED"
            if not reasons:
                reasons.append(
                    f"Survived Reviewer-2 falsification: concrete anchors verified, {contrast_summary}"
                )
            else:
                reasons.append(f"Survived with advisories: {contrast_summary}")
            remediation = ""

        verdict = FalsificationVerdict(
            node_id=node.id,
            title=node.title,
            status=status,
            generality_risk=generality_risk,
            specificity_score=specificity_score,
            has_differential_contrast=has_contrast,
            contrast_summary=contrast_summary,
            confounder_status=confounder_status,
            slop_flags=sorted(set(slop_flags)),
            reasons=reasons,
            remediation=remediation,
        )
        verdicts.append(verdict)

        if status != "SURVIVED":
            ledger.append(
                {
                    "node_id": node.id,
                    "title": node.title,
                    "stage": node.stage,
                    "status": status,
                    "generality_risk": generality_risk,
                    "slop_flags": verdict.slop_flags,
                    "obligation": node.obligation,
                    "reasons": reasons,
                    "remediation": remediation,
                }
            )

    total = len(verdicts)
    survived = sum(1 for v in verdicts if v.status == "SURVIVED")
    killed = sum(1 for v in verdicts if v.status == "KILLED_SLOP")
    abstained = sum(1 for v in verdicts if v.status == "ABSTAIN_NO_CONTRAST")
    slop_kill_rate = round((killed / total), 4) if total else 0.0
    gate_passed = total > 0 and killed == 0

    return FalsificationReport(
        case_id=graph.case_id,
        survived_count=survived,
        killed_slop_count=killed,
        abstain_count=abstained,
        slop_kill_rate=slop_kill_rate,
        gate_passed=gate_passed,
        verdicts=verdicts,
        slop_kill_ledger=ledger,
    )


def prune_killed_slop(
    graph: DecisionGraph, report: FalsificationReport
) -> DecisionGraph:
    """Return a clean DecisionGraph copy with `KILLED_SLOP` nodes excised and routing stitched."""
    killed_ids = {v.node_id for v in report.verdicts if v.status == "KILLED_SLOP"}
    if not killed_ids:
        return DecisionGraph.from_dict(copy.deepcopy(graph.to_dict()))

    cloned = DecisionGraph.from_dict(copy.deepcopy(graph.to_dict()))
    # Build forwarding map: if a surviving node pointed `on_pass` at a killed node,
    # stitch it forward to the killed node's `on_pass` target.
    next_map = {n.id: n.on_pass for n in cloned.nodes}

    def _resolve_target(target: str) -> str:
        seen: set[str] = set()
        cur = target
        while cur in killed_ids and cur not in seen:
            seen.add(cur)
            cur = next_map.get(cur, "APPROVE")
        return cur

    surviving_nodes: list[DecisionNode] = []
    for node in cloned.nodes:
        if node.id in killed_ids:
            continue
        node.on_pass = _resolve_target(node.on_pass)
        node.on_fail = _resolve_target(node.on_fail)
        node.on_abstain = _resolve_target(node.on_abstain)
        surviving_nodes.append(node)

    cloned.nodes = surviving_nodes
    return cloned


def save_falsification_report(report: FalsificationReport, out_path: Path) -> Path:
    """Persist falsification_report.json to disk."""
    return write_json(out_path, report.to_dict())
