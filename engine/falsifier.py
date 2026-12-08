"""Stage 3.5 — Adversarial Falsifier ('Reviewer-2 Slop Killer').

Kills tourist-level 'AI slop' claims before they can be compiled into production
evaluators or skills by enforcing 5 mechanical + epistemic falsification checks:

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
   its flags, reasons, causal-bridge status, and concrete remediation steps.
5. Causal-Bridge & Observed-Outcome Guard (`ABSTAIN_CAUSAL_LEAP`):
   - Rule 5A (Cross-Domain Causal Leap Block): Ensures that nodes making
     mechanism claims (especially `outreach_conversion`, `paid_funnel_conversion`,
     or `paper_ablation`) cite at least one observed `win` (or paired same-artifact
     observed `win`) originating from the SAME causal domain — preventing agents
     from claiming an outreach pitch converts using only vertical tender/review
     wins from another domain.
   - Rule 5B (Unobserved Speculative Hypothesis Block): Blocks nodes relying on
     free-text `before`/`after` revision diffs (`tacit_text_revision`) or
     hypothetical framing (`reframes`, `proposed`, `hypothetical`, `expected to`,
     `should convert`, `projected`) without an independent observed `win` in the
     claimed domain (`causal_bridge_status = "UNOBSERVED_HYPOTHESIS"`).
"""

from __future__ import annotations

import copy
from pathlib import Path
import re
from typing import Any

from engine.schema import (
    CausalBridgeStatus,
    DecisionGraph,
    DecisionNode,
    FalsificationReport,
    FalsificationStatus,
    FalsificationVerdict,
    Observation,
    SourceArtifact,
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

# Gate 5: Canonical Mechanism Domains & Evidence Mapping
STRICT_OBSERVED_WIN_DOMAINS: frozenset[str] = frozenset(
    {"outreach_conversion", "paid_funnel_conversion", "paper_ablation"}
)

SPECULATIVE_HYPOTHESIS_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("speculative_reframes", re.compile(r"\breframes?\b", re.IGNORECASE)),
    ("speculative_proposed", re.compile(r"\bproposed\b", re.IGNORECASE)),
    ("speculative_hypothetical", re.compile(r"\bhypothetical(?:ly)?\b", re.IGNORECASE)),
    ("speculative_expected_to", re.compile(r"\bexpected\s+to\b", re.IGNORECASE)),
    (
        "speculative_should_convert",
        re.compile(
            r"\bshould\s+(?:convert|outperform|lift|book|generate|improve|increase)\b",
            re.IGNORECASE,
        ),
    ),
    ("speculative_projected", re.compile(r"\bprojected\b", re.IGNORECASE)),
]

DOMAIN_SIGNAL_PATTERNS: dict[str, list[tuple[re.Pattern[str], int]]] = {
    "outreach_conversion": [
        (re.compile(r"\bcold\s+(?:email|outreach|dm|call|sequence|message|blast|send)s?\b", re.IGNORECASE), 4),
        (re.compile(r"\b(?:generic\s+cold|sent\s+generic\s+cold|cold\s+email\s+fatigue)\b", re.IGNORECASE), 4),
        (re.compile(r"\b(?:outbound|outreach)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:reply\s+rates?|\d+\s*/\s*\d+\s+repl(?:y|ies)|0\s+repl(?:y|ies)|positive\s+repl(?:y|ies)|zero\s+reply)\b", re.IGNORECASE), 4),
        (re.compile(r"\b(?:subject\s+lines?|follow\s+up\s+(?:sequence|touch|cadence)|touch\s+[1-9])\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:(?:starter|setup|ai|generic)\s+kit\s*(?:pitch|blast|outreach|email|send)s?|day\s+1\s+\w*\s*(?:starter|setup)\s+kit|no\s+generic\s+ai\s+starter\s+kit)\b", re.IGNORECASE), 4),
        (re.compile(r"\bpitch(?:es|ing)?\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:outbound\s+email|email\s+sequence|email\s+outreach|email\s+blast|emailing\s+info@|(?:director|md|ceo)\s+email)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:dm\s+(?:outreach|sequence|reply|pitch|conversion)|linkedin\s+(?:dm|outreach|message|sequence))\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:sender\s+reputation|prospect\s+repl(?:y|ies)|direct\s+.*\bsends?)\b", re.IGNORECASE), 3),
    ],
    "paid_funnel_conversion": [
        (re.compile(r"\b(?:meta\s+ads?|ad\s+longevity|ad\s+creative|paid\s+(?:ad|ads|traffic|funnel)|active\s+days)\b", re.IGNORECASE), 4),
        (re.compile(r"\b(?:landing\s+pages?|funnel\s+pages?|escape\s+hatch(?:es)?|nav\s+links?|zero\s+escape)\b", re.IGNORECASE), 4),
        (re.compile(r"\b(?:capi|meta\s+pixel|conversion\s+api|vsl|calendar\s+embed|calendly)\b", re.IGNORECASE), 4),
        (re.compile(r"\b(?:competing\s+ctas?|form\s+fields?|input\s+fields?|headline\s+proof|proof\s+markers?|video\s+hook|hook\s+qualifier|ad\s+promise|low\s+friction\s+capture)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:booked\s+calls?|call\s+booking)\b", re.IGNORECASE), 1),
    ],
    "paper_ablation": [
        (re.compile(r"\b(?:ablation|ablation\s+(?:lift|delta|table|load\s+bearing|negligible|theatre))\b", re.IGNORECASE), 4),
        (re.compile(r"\b(?:benchmark|f1\s+score|accuracy\s+delta|latency|pp\s+(?:combined\s+)?lift)\b|\+\d+(?:\.\d+)?\s*pp\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:paper\s+(?:limitations?|spec|method|assumptions?)|hidden\s+assumption|reproducible\s+artifact)\b", re.IGNORECASE), 4),
        (re.compile(r"\b(?:verifier\s+margin|ocr\s+confidence|schema\s+drift|span\s+hash|executable\s+method\s+step|model\s+component|algorithm(?:ic)?\s+(?:component|step|lift))\b", re.IGNORECASE), 3),
    ],
    "vertical_economics": [
        (re.compile(r"\bvertical\s+(?:target|targeting|decompilation|economics|qualification)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:compliance\s+(?:moat|logs?|wedge|audit|bottleneck)|statutory|regulatory|sopa|bif\s+act|arctick|haccp|as\s*4000)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:tender|procurement|austender|recurring\s+contract|preventative\s+sla|contract\s+value)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:review\s+leak|complaint\s+leak|missed\s+(?:emergency\s+)?calls?|slow\s+quoting|operational\s+bleed)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:manual\s+bottleneck\s+hire|manual\s+admin\s+ftes?|staffing\s+bottleneck|coordinator\s+payroll|incumbent\s+stack)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:delivery\s+contractor|mid\s+tier|insolvency|commercial\s+load|verified\s+ai\s+dns)\b", re.IGNORECASE), 2),
    ],
    "ops_process": [
        (re.compile(r"\b(?:margin\s+floor|margin\s+threshold|gross\s+margin)\b", re.IGNORECASE), 2),
        (re.compile(r"\b(?:quot(?:e|es|ing)|deposit|invoic(?:e|ing)|credit\s+(?:terms|check)|payment\s+terms)\b", re.IGNORECASE), 2),
        (re.compile(r"\b(?:policy\s+(?:exception|approval|conflict)|self\s+approved|executive\s+sign\s+off|director\s+review)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:lead\s+time|shop\s+scheduling|fabrication|overtime\s+surcharge|rush\s+(?:order|fabrication|exception)|plant\s+scheduling)\b", re.IGNORECASE), 3),
        (re.compile(r"\b(?:internal\s+ops|sop|work\s+order|approval\s+gate)\b", re.IGNORECASE), 2),
    ],
    "course_workflow": [
        (re.compile(r"\b(?:lesson|course|instructor|taught|worked\s+example|tutorial|caption)\b", re.IGNORECASE), 3),
    ],
}

OUTREACH_EVIDENCE_RE = re.compile(
    r"\b(?:outreach|cold\s+email|outbound|email\s+campaign|email\s+send|email\s+reply|"
    r"positive\s+reply|replied|reply\s+received|reply\s+rate|meeting\s+booked|"
    r"booked\s+call|call\s+booked|booked\s+meeting|demo\s+booked|interested\s+reply|"
    r"dm\s+reply|linkedin\s+reply|sequence\s+reply|prospect\s+replied|no\s+reply|"
    r"pitch\s+variant|email\s+sequence|cold\s+send|outreach\s+response)\b",
    re.IGNORECASE,
)

FUNNEL_ARTIFACT_KINDS: frozenset[str] = frozenset(
    {"meta_ad_library", "ad_library_json", "landing_page_html", "video_hook_script", "video_transcript"}
)
VERTICAL_ARTIFACT_KINDS: frozenset[str] = frozenset(
    {
        "vertical_tender_exhaust",
        "vertical_review_exhaust",
        "vertical_job_exhaust",
        "vertical_economics_and_regs",
    }
)
PAPER_ARTIFACT_KINDS: frozenset[str] = frozenset(
    {"paper_ablation_table", "paper_specification", "paper_spec_document"}
)
COURSE_ARTIFACT_KINDS: frozenset[str] = frozenset(
    {"course_lesson_markdown", "course_package_json", "course_captions"}
)
OUTREACH_ARTIFACT_KINDS: frozenset[str] = frozenset(
    {
        "outreach_ledger",
        "outreach_log",
        "cold_email_log",
        "email_campaign_csv",
        "outreach_replies",
        "outreach_transcript",
    }
)
REVISION_ARTIFACT_KINDS: frozenset[str] = frozenset({"before_snapshot", "after_revision"})


def _normalize_domain_text(text: str) -> str:
    return re.sub(r"[_/\-]+", " ", text)


def _detect_slop_hits(text: str) -> list[str]:
    hits: list[str] = []
    for label, pattern in SLOP_PLATITUDE_PATTERNS:
        if pattern.search(text):
            hits.append(label)
    return hits


def _detect_speculative_hits(text: str) -> list[str]:
    hits: list[str] = []
    for label, pattern in SPECULATIVE_HYPOTHESIS_PATTERNS:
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


def _graph_domain_hint(graph: DecisionGraph | None) -> str:
    if graph is None:
        return ""
    dom = _normalize_domain_text(graph.domain).lower()
    if "outreach" in dom or "cold email" in dom or "outbound" in dom:
        return "outreach_conversion"
    if "funnel" in dom or "ad " in dom:
        return "paid_funnel_conversion"
    if "paper" in dom or "ablation" in dom:
        return "paper_ablation"
    if "vertical" in dom or "industry" in dom:
        return "vertical_economics"
    if "ops" in dom or "quoting" in dom or "operational" in dom:
        return "ops_process"
    if "course" in dom or "lesson" in dom:
        return "course_workflow"
    return ""


def infer_node_mechanism_domain(
    node: DecisionNode, graph: DecisionGraph | None = None
) -> str:
    """Deterministically infer the causal mechanism domain a DecisionNode claims."""
    if node.mechanism_domain and node.mechanism_domain.strip():
        return node.mechanism_domain.strip().lower()

    pred_fields = " ".join(p.field for p in node.predicates)
    cues_text = " ".join(node.cues)
    # Use the node's own claim surface (exclude downstream `counter_seam` so vertical
    # qualification gates aren't misclassified by suggested outreach positioning).
    raw_surface = " ".join(
        [node.id, node.stage, node.title, node.question, pred_fields, cues_text, node.obligation]
    )
    surface = _normalize_domain_text(raw_surface)

    scores: dict[str, int] = {}
    for domain, patterns in DOMAIN_SIGNAL_PATTERNS.items():
        total = 0
        for pat, weight in patterns:
            if pat.search(surface):
                total += weight
        scores[domain] = total

    # Strict channel/experimental mechanism claims take precedence over vertical/ops
    # background vocabulary whenever strongly asserted (score >= 3).
    strict_order = ("outreach_conversion", "paid_funnel_conversion", "paper_ablation")
    best_strict_domain = max(strict_order, key=lambda d: (scores[d], -strict_order.index(d)))
    if scores[best_strict_domain] >= 3:
        return best_strict_domain

    hint = _graph_domain_hint(graph)
    non_strict_order = ("vertical_economics", "ops_process", "course_workflow")
    best_non_strict = max(
        non_strict_order,
        key=lambda d: (scores[d], 1 if d == hint else 0, -non_strict_order.index(d)),
    )
    if scores[best_non_strict] > 0:
        return best_non_strict

    if scores[best_strict_domain] > 0:
        return best_strict_domain

    return hint or "general"


def _extract_artifact_text_surface(artifact: SourceArtifact) -> str:
    chunks: list[str] = [artifact.path, artifact.kind, artifact.excerpt]
    cols = artifact.metadata.get("columns")
    if isinstance(cols, list):
        chunks.extend(str(c) for c in cols)
    diffs = artifact.extracted_signals.get("structural_diffs")
    if isinstance(diffs, list):
        for item in diffs:
            if isinstance(item, dict):
                if "diff_line" in item:
                    chunks.append(str(item["diff_line"]))
                else:
                    chunks.append(
                        f"{item.get('field', '')} {item.get('before', '')} {item.get('after', '')}"
                    )
    return " ".join(chunks)


def infer_observation_evidence_domain(
    obs: Observation, artifact: SourceArtifact | None = None
) -> str:
    """Map an observation and its backing SourceArtifact to its observed causal domain."""
    if artifact is not None:
        kind = artifact.kind.strip().lower()
        adapter = artifact.adapter.strip().lower()

        if kind in FUNNEL_ARTIFACT_KINDS or adapter == "funnel_binary":
            return "paid_funnel_conversion"
        if kind in VERTICAL_ARTIFACT_KINDS or adapter == "vertical_binary":
            return "vertical_economics"
        if kind in PAPER_ARTIFACT_KINDS or adapter == "paper_binary":
            return "paper_ablation"
        if kind in COURSE_ARTIFACT_KINDS or adapter == "course_binary":
            return "course_workflow"
        if kind in OUTREACH_ARTIFACT_KINDS:
            return "outreach_conversion"
        if kind in ("tabular_ledger", "ops_ledger_csv", "transcript_or_email", "ops_json") or adapter == "ops_binary":
            surface = _normalize_domain_text(
                " ".join([_extract_artifact_text_surface(artifact), obs.cue, obs.action, obs.outcome])
            )
            if OUTREACH_EVIDENCE_RE.search(surface):
                return "outreach_conversion"
            return "ops_process"

    obs_surface = _normalize_domain_text(f"{obs.cue} {obs.action} {obs.outcome} {obs.actor}")
    if OUTREACH_EVIDENCE_RE.search(obs_surface):
        return "outreach_conversion"
    for domain in ("paid_funnel_conversion", "paper_ablation", "vertical_economics", "ops_process", "course_workflow"):
        for pat, _ in DOMAIN_SIGNAL_PATTERNS[domain]:
            if pat.search(obs_surface):
                return domain
    return "general"


def _artifact_is_speculative_or_revision(artifact: SourceArtifact | None) -> tuple[bool, list[str]]:
    if artifact is None:
        return False, []
    is_revision = artifact.kind.strip().lower() in REVISION_ARTIFACT_KINDS
    spec_hits = _detect_speculative_hits(_extract_artifact_text_surface(artifact))
    return (is_revision or bool(spec_hits)), spec_hits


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


def _assess_causal_bridge(
    node: DecisionNode,
    graph: DecisionGraph,
    cited_obs: list[Observation],
    all_obs: list[Observation],
    art_by_id: dict[str, SourceArtifact],
) -> dict[str, Any]:
    """Gate 5: Audit causal-domain alignment (Rule 5A) and speculative hypotheses (Rule 5B)."""
    claimed_domain = infer_node_mechanism_domain(node, graph)
    if not cited_obs or claimed_domain == "general":
        return {
            "causal_bridge_status": "N/A",
            "claimed_domain": claimed_domain,
            "observed_win_domains": [],
            "flags": [],
            "reasons": [],
            "remediation": "",
        }

    cited_artifact_ids = {o.artifact_id for o in cited_obs}
    artifact_obs = [o for o in all_obs if o.artifact_id in cited_artifact_ids]

    # Inspect speculative framing and text-revision diff reliance on cited evidence
    has_text_revision_diff = any(
        o.cue.strip().lower() == "tacit_text_revision" for o in cited_obs
    )
    has_any_revision_artifact = any(
        (art_by_id.get(aid) is not None and art_by_id[aid].kind.strip().lower() in REVISION_ARTIFACT_KINDS)
        for aid in cited_artifact_ids
    )
    speculative_hits: set[str] = set()
    for aid in cited_artifact_ids:
        art = art_by_id.get(aid)
        if art is not None:
            speculative_hits.update(_detect_speculative_hits(_extract_artifact_text_surface(art)))
    for obs in cited_obs:
        speculative_hits.update(_detect_speculative_hits(f"{obs.action} {obs.outcome}"))

    # Collect independent non-speculative observed `win` observations in cited artifacts
    independent_cited_wins: list[Observation] = []
    for obs in artifact_obs:
        if obs.polarity != "win":
            continue
        art = art_by_id.get(obs.artifact_id)
        is_spec_or_rev, _ = _artifact_is_speculative_or_revision(art)
        if is_spec_or_rev:
            continue
        if _detect_speculative_hits(f"{obs.action} {obs.outcome}"):
            continue
        independent_cited_wins.append(obs)

    observed_win_domains = sorted(
        {
            infer_observation_evidence_domain(o, art_by_id.get(o.artifact_id))
            for o in independent_cited_wins
        }
    )
    has_same_domain_cited_win = claimed_domain in observed_win_domains

    # Corpus-level independent wins (for distinguishing same-domain peer contrast vs cross-domain)
    corpus_win_domains = sorted(
        {
            infer_observation_evidence_domain(o, art_by_id.get(o.artifact_id))
            for o in all_obs
            if o.polarity == "win"
            and not _artifact_is_speculative_or_revision(art_by_id.get(o.artifact_id))[0]
            and not _detect_speculative_hits(f"{o.action} {o.outcome}")
        }
    )

    flags: list[str] = []
    reasons: list[str] = []

    # Rule 5B: Unobserved Speculative Hypothesis Block
    speculative_triggered = (
        has_text_revision_diff
        or bool(speculative_hits)
        or (claimed_domain in STRICT_OBSERVED_WIN_DOMAINS and has_any_revision_artifact)
    ) and not has_same_domain_cited_win

    if speculative_triggered:
        flags.append("unobserved_speculative_hypothesis")
        if has_text_revision_diff:
            flags.append("unverified_text_revision_diff")
        flags.extend(sorted(speculative_hits))
        detail_parts: list[str] = []
        if has_text_revision_diff or has_any_revision_artifact:
            detail_parts.append("a before/after revision diff (`tacit_text_revision`)")
        if speculative_hits:
            detail_parts.append(
                f"hypothetical language ({', '.join(sorted(speculative_hits))})"
            )
        reasons.append(
            f"Unobserved speculative hypothesis (Gate 5B): node claims '{claimed_domain}' "
            f"relying on {' and '.join(detail_parts)} with 0 independent observed 'win' "
            f"observations in '{claimed_domain}'."
        )

    # Rule 5A: Cross-Domain Causal Leap Block
    cross_domain_cited_wins = bool(observed_win_domains) and not has_same_domain_cited_win
    strict_missing_domain_win = (
        claimed_domain in STRICT_OBSERVED_WIN_DOMAINS
        and not has_same_domain_cited_win
        and bool(corpus_win_domains)
        and claimed_domain not in corpus_win_domains
    )
    causal_leap_triggered = cross_domain_cited_wins or strict_missing_domain_win

    if causal_leap_triggered:
        flags.append("cross_domain_causal_leap")
        actual_domains = observed_win_domains or corpus_win_domains
        reasons.append(
            f"Cross-domain causal leap (Gate 5A): node claims '{claimed_domain}' mechanism, "
            f"but 0 observed 'win' observations originate from '{claimed_domain}' "
            f"(observed win evidence comes only from: {', '.join(actual_domains)})."
        )

    causal_bridge_status: CausalBridgeStatus
    remediation = ""
    if speculative_triggered:
        causal_bridge_status = "UNOBSERVED_HYPOTHESIS"
        remediation = (
            f"Do not treat an unverified before/after draft or hypothetical projection as "
            f"observed contrast. Run a live test in '{claimed_domain}' and cite at least one "
            f"independent observed 'win' observation from '{claimed_domain}' before promoting."
        )
    elif causal_leap_triggered:
        causal_bridge_status = "CAUSAL_LEAP"
        remediation = (
            f"Cited 'win' observations belong to {', '.join(observed_win_domains or corpus_win_domains)}, "
            f"not '{claimed_domain}'. Either narrow the node's claim strictly to its observed "
            f"evidence domain or collect real same-channel observed 'win' evidence in '{claimed_domain}'."
        )
    else:
        causal_bridge_status = "VERIFIED"

    return {
        "causal_bridge_status": causal_bridge_status,
        "claimed_domain": claimed_domain,
        "observed_win_domains": observed_win_domains,
        "flags": sorted(set(flags)),
        "reasons": reasons,
        "remediation": remediation,
    }


def falsify_graph(graph: DecisionGraph) -> FalsificationReport:
    """Run Reviewer-2 Adversarial Falsification (Gates 1-5) across every DecisionNode."""
    obs_by_id = {o.id: o for o in graph.observations}
    art_by_id = {a.id: a for a in graph.artifacts}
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

        # Check 5: Causal-Bridge & Observed-Outcome Guard (Rules 5A & 5B)
        bridge = _assess_causal_bridge(node, graph, cited_obs, graph.observations, art_by_id)
        causal_bridge_status: CausalBridgeStatus = bridge["causal_bridge_status"]
        claimed_domain: str = bridge["claimed_domain"]
        observed_win_domains: list[str] = bridge["observed_win_domains"]
        causal_bridge_failed = causal_bridge_status in ("CAUSAL_LEAP", "UNOBSERVED_HYPOTHESIS")
        if causal_bridge_failed:
            slop_flags.extend(bridge["flags"])
            reasons.extend(bridge["reasons"])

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
        if causal_bridge_failed:
            risk += 0.35
        generality_risk = round(min(1.0, risk), 3)
        specificity_score = round(max(0.0, 1.0 - generality_risk), 3)

        # Final Reviewer-2 Verdict (precedence: KILLED_SLOP > ABSTAIN_CAUSAL_LEAP > ABSTAIN_NO_CONTRAST > SURVIVED)
        killed_by_slop = (
            only_theatre
            or len(slop_hits) >= 2
            or (len(slop_hits) >= 1 and not has_anchor)
            or (vacuous_ce and not has_anchor)
        )

        status: FalsificationStatus
        if killed_by_slop:
            status = "KILLED_SLOP"
            remediation = (
                "Delete brochure platitudes or cosmetic modules. Replace with a concrete "
                "quantitative/structural predicate grounded in contrastive Win-vs-Loss or Ablation evidence."
            )
        elif causal_bridge_failed:
            status = "ABSTAIN_CAUSAL_LEAP"
            remediation = bridge["remediation"]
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
            causal_bridge_status=causal_bridge_status,
            claimed_domain=claimed_domain,
            observed_win_domains=observed_win_domains,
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
                    "causal_bridge_status": causal_bridge_status,
                    "claimed_domain": claimed_domain,
                    "observed_win_domains": observed_win_domains,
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
    causal_leaps = sum(1 for v in verdicts if v.status == "ABSTAIN_CAUSAL_LEAP")
    slop_kill_rate = round((killed / total), 4) if total else 0.0
    gate_passed = total > 0 and killed == 0 and causal_leaps == 0

    return FalsificationReport(
        case_id=graph.case_id,
        survived_count=survived,
        killed_slop_count=killed,
        abstain_count=abstained,
        causal_leap_count=causal_leaps,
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
