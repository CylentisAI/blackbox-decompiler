"""Vertical / Industry Binary Decompiler Adapter.

Decompiles raw economic & operational exhaust from an unfamiliar industry
(never brochures) into structured signals and contrastive observations:
- Review / Complaint Leaks (`reviews*.json`, `complaints*.csv`):
  Contrasts 1-3 star operational bleed leaks (missed calls, slow quoting,
  billing disputes, scheduling delays, compliance bottlenecks) against 4-5 star
  wins.
- Procurement / Tender Awards (`tenders*.json`, `awards*.csv`):
  Extracts contract values, recurring buyer categories, turnaround/margin
  spreads, and incumbent concentration seams.
- Job-Spec Exhaust (`jobs*.json`, `hiring*.md`, `hiring*.txt`):
  Mines manual bottleneck roles, incumbent software stacks (Xero, MYOB,
  Simpro, ServiceM8, Procore, Buildxact, Pronto, Cin7, HubSpot, Salesforce,
  M365, SharePoint), and payroll cost anchors.
- Unit Economics / Regulatory Constraints (`economics*.json`, `regulations*.md`,
  `vertical*.json`):
  Extracts margin floors, statutory deadlines, penalty triggers, and software
  lock-in seams.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import re
from typing import Any

from engine.adapters.base import BinaryAdapter, register_adapter, stable_id
from engine.schema import Observation, SourceArtifact

VERTICAL_TOKENS: frozenset[str] = frozenset(
    {
        "vertical",
        "industry",
        "review",
        "reviews",
        "complaint",
        "complaints",
        "tender",
        "tenders",
        "award",
        "awards",
        "hiring",
        "jobs",
        "jobspec",
        "economics",
        "regulation",
        "regulations",
        "compliance",
    }
)

LEAK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("missed_calls", re.compile(r"\b(?:no\s+answer|never\s+called\s+back|missed\s+calls?|voicemail|unreachable|phone\s+rings?|dodged\s+phone\s+calls?)\b", re.IGNORECASE)),
    ("slow_quoting", re.compile(r"\b(?:slow\s+quote|waiting\s+(?:days|weeks|months)\s+for\s+a?\s*quote|quote\s+delay|never\s+sent\s+quote|quoting\s+took)\b", re.IGNORECASE)),
    ("scheduling_failure", re.compile(r"\b(?:no[- ]show|late\s+tech|rescheduled\s+twice|double[- ]booked|missed\s+window|dispatch\s+chaos|scheduling|extension\s+of\s+time|eot\s+delay)\b", re.IGNORECASE)),
    ("billing_dispute", re.compile(r"\b(?:wrong\s+invoice|overcharged|billing\s+error|surprise\s+charge|double\s+billed|statement\s+mismatch|back[- ]?charge|set[- ]?off)\b", re.IGNORECASE)),
    ("variation_dispute", re.compile(r"\b(?:variation\s+(?:dispute|claim|blowout|order)|verbal\s+(?:approval|yes)|unapproved\s+variation|scope\s+creep|time[- ]bar)\b", re.IGNORECASE)),
    ("payment_claim_dispute", re.compile(r"\b(?:progress\s+claim|payment\s+(?:claim|schedule)|withheld\s+payment|retention\s+(?:withheld|monies)|adjudication|non[- ]payers?)\b", re.IGNORECASE)),
    ("defect_ghosting", re.compile(r"\b(?:unresolved\s+defect|defect\s+rectification|rectify\s+defect|ghosted|unanswered\s+emails?)\b", re.IGNORECASE)),
    ("compliance_bottleneck", re.compile(r"\b(?:missing\s+cert|certificate\s+delay|audit\s+fail|whs\s+paperwork|compliance\s+report|logbook\s+missing|swms|inductions?)\b", re.IGNORECASE)),
    ("manual_rekeying", re.compile(r"\b(?:re[- ]?key|double\s+entry|manual\s+spreadsheet|typed\s+twice|copy[- ]?paste|paper\s+job\s+card)\b", re.IGNORECASE)),
]

SOFTWARE_STACK_RE = re.compile(
    r"\b(Xero|MYOB|Simpro|ServiceM8|Tradify|Procore|Jobpac|HammerTech|Payapps|Aconex|Assignar|"
    r"Buildxact|Pronto|Cin7|NetSuite|SAP|Viewpoint|COINS|Sage|Dynamics\s*365|"
    r"HubSpot|Salesforce|Microsoft\s*365|M365|SharePoint|Google\s+Workspace|AroFlo|Fergus|"
    r"Deputy|Employment\s+Hero|Cliniko|Halaxy|SevenRooms|ImPOS|Lightspeed)\b",
    re.IGNORECASE,
)

SALARY_RE = re.compile(r"\$\s?\d{2,3}(?:,\d{3}|[kK])\b")

REGULATORY_RE = re.compile(
    r"\b(AS/NZS\s*\d+|AS\s*4000|AS\s*4902|AS\s*4300|ISO\s*\d+|WHS|HACCP|ARCtick|QBCC|"
    r"SOPA|Security\s+of\s+Payment(?:\s+Act)?|BIF\s+Act|NSW\s+Building\s+Commission|"
    r"Fair\s+Work|TGA|AHPRA|ASIC|time[- ]bars?|penalty\s+units?|"
    r"(?:mandatory\s+)?\d+\s*(?:business|calendar)?\s*(?:day|hour|month)s?|"
    r"statutory|penalty|fine\s+up\s+to\s+\$[\d,]+)\b",
    re.IGNORECASE,
)


def _parse_float(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    cleaned = re.sub(r"[^0-9.\-]", "", str(raw))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


class VerticalBinaryAdapter(BinaryAdapter):
    """Decompile industry/vertical economic exhaust into contrastive observations."""

    name = "vertical_binary"
    description = (
        "Decompiles industry/vertical exhaust: review complaint leaks, tender/procurement "
        "awards, job-ad manual bottleneck specs, and unit-economics/regulatory traps."
    )

    def can_handle(self, path: Path, case_dir: Path) -> bool:
        suffix = path.suffix.lower()
        tokens = set(re.split(r"[^a-z0-9]+", path.stem.lower()))
        if not (tokens & VERTICAL_TOKENS):
            return False
        return suffix in (".json", ".csv", ".md", ".txt")

    def decompile_file(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact | None, list[Observation]]:
        suffix = path.suffix.lower()
        tokens = set(re.split(r"[^a-z0-9]+", path.stem.lower()))

        if tokens & {"review", "reviews", "complaint", "complaints"}:
            return self._decompile_reviews(path, case_dir, suffix)
        if tokens & {"tender", "tenders", "award", "awards"}:
            return self._decompile_tenders(path, case_dir, suffix)
        if tokens & {"hiring", "jobs", "jobspec"}:
            return self._decompile_jobs(path, case_dir, suffix)
        return self._decompile_economics_or_regs(path, case_dir, suffix)

    def _decompile_reviews(
        self, path: Path, case_dir: Path, suffix: str
    ) -> tuple[SourceArtifact, list[Observation]]:
        rows: list[dict[str, Any]] = []
        if suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = data if isinstance(data, list) else data.get("reviews", data.get("items", []))
        elif suffix == ".csv":
            with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
                rows = list(csv.DictReader(f))

        leak_counts: dict[str, int] = {}
        low_star = 0
        high_star = 0
        observations: list[Observation] = []

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="vertical_review_exhaust",
            metadata={"review_count": len(rows)},
            excerpt=f"Review/complaint exhaust ({len(rows)} records)",
            extracted_signals={},
        )

        for idx, row in enumerate(rows, start=1):
            rating = _parse_float(row.get("rating") or row.get("stars"))
            text = str(row.get("text") or row.get("excerpt") or row.get("comment") or "")
            operator = str(row.get("company") or row.get("operator") or f"operator_{idx}")
            matched_leaks = [tag for tag, pat in LEAK_PATTERNS if pat.search(text)]
            for tag in matched_leaks:
                leak_counts[tag] = leak_counts.get(tag, 0) + 1

            if rating is not None and rating <= 3.0:
                low_star += 1
                cue = f"review_leak:{matched_leaks[0]}" if matched_leaks else "review_leak:unspecified"
                observations.append(
                    Observation(
                        id=stable_id("obs_vrev", f"{path.stem}_{operator}", idx),
                        artifact_id=artifact.id,
                        span=f"review:{idx} ({rating:.1f}*, {operator})",
                        actor="end_customer",
                        cue=cue,
                        action=f"tags={matched_leaks}; text={text[:110]}",
                        outcome=f"operational_bleed ({rating:.1f} stars)",
                        polarity="loss",
                    )
                )
            elif rating is not None and rating >= 4.5:
                high_star += 1
                observations.append(
                    Observation(
                        id=stable_id("obs_vrev", f"{path.stem}_{operator}", idx),
                        artifact_id=artifact.id,
                        span=f"review:{idx} ({rating:.1f}*, {operator})",
                        actor="end_customer",
                        cue="fast_reliable_execution",
                        action=text[:110],
                        outcome=f"retained_customer ({rating:.1f} stars)",
                        polarity="win",
                    )
                )

        artifact.extracted_signals = {
            "total_reviews": len(rows),
            "low_star_leaks": low_star,
            "high_star_wins": high_star,
            "leak_tag_counts": dict(sorted(leak_counts.items(), key=lambda kv: (-kv[1], kv[0]))),
        }
        artifact.excerpt = (
            f"Reviews ({len(rows)}): {low_star} bleed leaks (<=3*) vs {high_star} wins (>=4.5*); "
            f"top leaks={list(artifact.extracted_signals['leak_tag_counts'])[:3]}"
        )
        return artifact, observations

    def _decompile_tenders(
        self, path: Path, case_dir: Path, suffix: str
    ) -> tuple[SourceArtifact, list[Observation]]:
        rows: list[dict[str, Any]] = []
        if suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = data if isinstance(data, list) else data.get("tenders", data.get("awards", []))
        elif suffix == ".csv":
            with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
                rows = list(csv.DictReader(f))

        values: list[float] = []
        categories: dict[str, int] = {}
        observations: list[Observation] = []

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="vertical_tender_exhaust",
            metadata={"award_count": len(rows)},
            excerpt=f"Tender/procurement awards ({len(rows)} records)",
            extracted_signals={},
        )

        for idx, row in enumerate(rows, start=1):
            val = _parse_float(row.get("value_aud") or row.get("contract_value") or row.get("value"))
            margin = _parse_float(row.get("margin_pct") or row.get("gross_margin_pct"))
            cat = str(row.get("category") or row.get("scope") or "general")
            buyer = str(row.get("buyer") or row.get("agency") or f"buyer_{idx}")
            status = str(row.get("status") or "awarded").lower()
            if val is not None:
                values.append(val)
            categories[cat] = categories.get(cat, 0) + 1

            is_high_value = (val is not None and val >= 150000) and (margin is None or margin >= 20.0)
            is_low_margin = (margin is not None and margin < 15.0) or status in ("lost", "disqualified", "no_bid")
            if is_low_margin:
                polarity = "loss"
                cue = "low_margin_or_lost_tender"
                outcome = f"tender_bleed (val={val}, margin={margin}%, status={status})"
            elif is_high_value:
                polarity = "win"
                cue = "high_value_tender_seam"
                outcome = f"defensible_award (val={val}, margin={margin}%)"
            else:
                polarity = "neutral"
                cue = "standard_tender_award"
                outcome = f"mid_tier_award (val={val})"

            observations.append(
                Observation(
                    id=stable_id("obs_vtnd", f"{path.stem}_{buyer}", idx),
                    artifact_id=artifact.id,
                    span=f"tender:{idx} ({buyer})",
                    actor="procurement_market",
                    cue=cue,
                    action=f"category={cat}; value_aud={val}; margin_pct={margin}; status={status}",
                    outcome=outcome,
                    polarity=polarity,
                )
            )

        artifact.extracted_signals = {
            "award_count": len(rows),
            "total_value_aud": round(sum(values), 2) if values else 0.0,
            "median_value_aud": round(sorted(values)[len(values) // 2], 2) if values else 0.0,
            "categories": categories,
        }
        artifact.excerpt = (
            f"Tenders ({len(rows)}): total=${artifact.extracted_signals['total_value_aud']:,.0f}, "
            f"median=${artifact.extracted_signals['median_value_aud']:,.0f}"
        )
        return artifact, observations

    def _decompile_jobs(
        self, path: Path, case_dir: Path, suffix: str
    ) -> tuple[SourceArtifact, list[Observation]]:
        jobs: list[dict[str, Any]] = []
        if suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            jobs = data if isinstance(data, list) else data.get("jobs", data.get("postings", []))
        else:
            raw = path.read_text(encoding="utf-8", errors="replace")
            jobs = [{"title": path.stem, "description": raw}]

        stacks_found: set[str] = set()
        salaries_found: list[str] = []
        manual_signals: list[str] = []
        observations: list[Observation] = []

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="vertical_job_exhaust",
            metadata={"posting_count": len(jobs)},
            excerpt=f"Job posting exhaust ({len(jobs)} roles)",
            extracted_signals={},
        )

        for idx, job in enumerate(jobs, start=1):
            title = str(job.get("title") or f"role_{idx}")
            desc = str(job.get("description") or job.get("body") or "")
            combined = f"{title} {desc}"
            stacks = sorted({m.group(1) for m in SOFTWARE_STACK_RE.finditer(combined)})
            stacks_found.update(stacks)
            salaries = sorted({m.group(0) for m in SALARY_RE.finditer(combined)})
            salaries_found.extend(salaries)
            leaks = [tag for tag, pat in LEAK_PATTERNS if pat.search(combined)]
            if re.search(r"\b(?:manual|spreadsheet|excel|reconcil|chase|admin|coordinat|schedul|data\s+entry)\b", combined, re.IGNORECASE):
                leaks.append("manual_admin_headcount")
            leaks = sorted(set(leaks))
            manual_signals.extend(leaks)

            observations.append(
                Observation(
                    id=stable_id("obs_vjob", f"{path.stem}_{title}", idx),
                    artifact_id=artifact.id,
                    span=f"job:{idx} ({title[:45]})",
                    actor="hiring_operator",
                    cue="manual_bottleneck_hire" if leaks else "technical_role_hire",
                    action=f"stack={stacks}; salaries={salaries}; bottlenecks={leaks}",
                    outcome="payroll_spent_on_manual_glue" if leaks else "core_capacity_hire",
                    polarity="loss" if leaks else "neutral",
                )
            )

        artifact.extracted_signals = {
            "posting_count": len(jobs),
            "incumbent_stack": sorted(stacks_found),
            "salary_anchors": sorted(set(salaries_found)),
            "bottleneck_signals": sorted(set(manual_signals)),
        }
        artifact.excerpt = (
            f"Job exhaust ({len(jobs)} roles): stack={sorted(stacks_found)[:6]}; "
            f"salaries={sorted(set(salaries_found))[:4]}"
        )
        return artifact, observations

    def _decompile_economics_or_regs(
        self, path: Path, case_dir: Path, suffix: str
    ) -> tuple[SourceArtifact, list[Observation]]:
        raw = path.read_text(encoding="utf-8", errors="replace")
        regs = sorted({m.group(0) for m in REGULATORY_RE.finditer(raw)})
        stacks = sorted({m.group(1) for m in SOFTWARE_STACK_RE.finditer(raw)})
        meta: dict[str, Any] = {}
        if suffix == ".json":
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    meta = {k: v for k, v in parsed.items() if isinstance(v, (str, int, float, bool))}
            except Exception:
                pass

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="vertical_economics_and_regs",
            metadata=meta,
            excerpt=f"Vertical economics/regulatory exhaust: regs={regs[:4]}, stack={stacks[:4]}",
            extracted_signals={
                "regulatory_hooks": regs,
                "incumbent_stack": stacks,
                "scalars": meta,
            },
        )
        observations: list[Observation] = []
        if regs:
            observations.append(
                Observation(
                    id=stable_id("obs_vreg", path.stem, 1),
                    artifact_id=artifact.id,
                    span=f"regs:{path.name}",
                    actor="regulator",
                    cue="statutory_compliance_moat",
                    action=f"regulatory_hooks={regs}",
                    outcome="non_optional_audit_trail_demand",
                    polarity="win",
                )
            )
        if stacks:
            observations.append(
                Observation(
                    id=stable_id("obs_vstack", path.stem, 2),
                    artifact_id=artifact.id,
                    span=f"stack:{path.name}",
                    actor="incumbent_vendor",
                    cue="incumbent_stack_lockin",
                    action=f"incumbent_stack={stacks}",
                    outcome="integration_seam_identified",
                    polarity="revision",
                )
            )
        return artifact, observations


register_adapter(VerticalBinaryAdapter())
