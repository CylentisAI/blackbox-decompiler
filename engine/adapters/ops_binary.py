"""Operational Corpus Binary Decompiler Adapter.

Decompiles client operational corpora from:
- Call transcripts / emails (`.txt`, `.md`, `.json` — extracts quoted numbers,
  approval/rejection cues, actor attributions, revisions).
- Tabular exports (`.csv`, `.tsv`, `.json` — parses numeric columns, detects
  pricing/margin variance and policy exceptions).
- Before/after job pairs (`before.*` vs `after.*` — computes exact structural
  diffs to surface tacit human corrections).
"""

from __future__ import annotations

import csv
import difflib
import json
from pathlib import Path
import re
import statistics
from typing import Any

from engine.adapters.base import BinaryAdapter, register_adapter, stable_id
from engine.schema import Observation, SourceArtifact

ACTOR_LINE_RE = re.compile(r"^(?:From:\s*|\[?([A-Z][a-zA-Z ._-]{1,30})\]?\s*:\s*)(.+)$")
NUMBER_RE = re.compile(r"(\$?\d[\d,]*(?:\.\d+)?%?)")
APPROVE_RE = re.compile(r"\b(approv(?:e|ed|al)|sign(?:ed)?\s*off|green[\s-]?light|accept(?:ed)?|proceed)\b", re.IGNORECASE)
REJECT_RE = re.compile(r"\b(reject(?:ed)?|decline(?:d)?|no[\s-]?go|hold|escalat(?:e|ed)|veto|block(?:ed)?)\b", re.IGNORECASE)
REVISE_RE = re.compile(r"\b(revis(?:e|ed|ion)|adjust(?:ed)?|override|change(?:d)?|bump(?:ed)?|re-?quote|discount)\b", re.IGNORECASE)
CUE_TAG_RE = re.compile(r"\[cue:([a-zA-Z0-9_.-]+)\]", re.IGNORECASE)


def _to_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return float(val)
    cleaned = str(val).strip().replace("$", "").replace(",", "").replace("%", "")
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def _infer_cue_from_line(line: str) -> str:
    explicit = CUE_TAG_RE.search(line)
    if explicit:
        return explicit.group(1).lower()
    low = line.lower()
    if "margin" in low:
        return "margin_threshold"
    if "rush" in low or "urgent" in low or "lead time" in low or "lead_time" in low:
        return "rush_lead_time"
    if "discount" in low:
        return "discount_exception"
    if "deposit" in low or "credit" in low or "payment" in low:
        return "credit_or_deposit_terms"
    if "custom" in low or "engineering" in low or "spec" in low:
        return "custom_spec_review"
    if any(
        tok in low
        for tok in ("outreach", "cold email", "positive reply", "replied", "booked call", "meeting booked", "demo booked")
    ):
        return "outreach_response"
    return "operational_judgment"


class OpsBinaryAdapter(BinaryAdapter):
    """Decompile call transcripts, emails, tabular ledgers, and before/after pairs."""

    name = "ops_binary"
    description = (
        "Decompiles operational corpora: transcripts/emails, CSV/TSV ledgers, "
        "and before/after revision pairs."
    )

    def can_handle(self, path: Path, case_dir: Path) -> bool:
        name = path.name.lower()
        suffix = path.suffix.lower()
        tokens = set(re.split(r"[^a-z0-9]+", path.stem.lower()))
        if name.startswith("before.") or name.startswith("after.") or "_before." in name or "_after." in name:
            return True
        reserved_other = {
            "lesson", "lessons", "module", "modules", "course", "caption",
            "video", "hook", "storyboard",
            "vertical", "industry", "review", "reviews", "complaint", "complaints",
            "tender", "tenders", "award", "awards", "hiring", "jobs", "jobspec",
            "economics", "regulation", "regulations", "compliance",
            "paper", "arxiv", "ablation", "ablations", "benchmark", "benchmarks",
            "method", "limitations", "neurips", "iclr", "icml",
        }
        if suffix in (".csv", ".tsv"):
            if tokens & reserved_other:
                return False
            return True
        if suffix in (".txt", ".md"):
            if tokens & reserved_other:
                return False
            return True
        if suffix == ".json":
            if tokens & {"transcript", "email", "ops", "ledger", "quote", "job", "ticket"}:
                return True
        return False

    def decompile_case(
        self, case_dir: Path, files: list[Path]
    ) -> tuple[list[SourceArtifact], list[Observation]]:
        artifacts: list[SourceArtifact] = []
        observations: list[Observation] = []

        # Detect before/after pairs first so we compute exact structural diffs.
        before_map: dict[tuple[Path, str], Path] = {}
        after_map: dict[tuple[Path, str], Path] = {}
        paired_paths: set[Path] = set()

        for path in files:
            low = path.name.lower()
            stem = path.stem.lower()
            if low.startswith("before."):
                key = (path.parent, path.suffix.lower())
                before_map[key] = path
            elif low.startswith("after."):
                key = (path.parent, path.suffix.lower())
                after_map[key] = path
            elif stem.endswith("_before"):
                key = (path.parent, stem[:-7] + path.suffix.lower())
                before_map[key] = path
            elif stem.endswith("_after"):
                key = (path.parent, stem[:-6] + path.suffix.lower())
                after_map[key] = path

        for key, before_path in sorted(before_map.items(), key=lambda item: str(item[1])):
            if key in after_map:
                after_path = after_map[key]
                paired_paths.add(before_path)
                paired_paths.add(after_path)
                pair_arts, pair_obs = self._decompile_before_after_pair(
                    before_path, after_path, case_dir
                )
                artifacts.extend(pair_arts)
                observations.extend(pair_obs)

        for path in files:
            if path in paired_paths:
                continue
            if self.can_handle(path, case_dir):
                art, obs = self.decompile_file(path, case_dir)
                if art is not None:
                    artifacts.append(art)
                observations.extend(obs)

        return artifacts, observations

    def decompile_file(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact | None, list[Observation]]:
        suffix = path.suffix.lower()
        if suffix in (".csv", ".tsv"):
            return self._decompile_table(path, case_dir, delimiter="\t" if suffix == ".tsv" else ",")
        if suffix == ".json":
            return self._decompile_ops_json(path, case_dir)
        if suffix in (".txt", ".md"):
            return self._decompile_text_comm(path, case_dir)
        return None, []

    def _decompile_text_comm(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact, list[Observation]]:
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        numbers = NUMBER_RE.findall(text)
        actors_seen: set[str] = set()
        observations: list[Observation] = []

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="transcript_or_email",
            metadata={"line_count": len(lines)},
            excerpt=" ".join(ln.strip() for ln in lines[:4] if ln.strip()),
            extracted_signals={
                "quoted_numbers": numbers[:30],
                "actors": [],
            },
        )

        current_actor = "unknown"
        for lineno, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            m = ACTOR_LINE_RE.match(line)
            utterance = line
            if m:
                if m.group(1):
                    current_actor = m.group(1).strip()
                    actors_seen.add(current_actor)
                utterance = m.group(2).strip()
            elif line.lower().startswith("from:"):
                current_actor = line.split(":", 1)[1].strip()
                actors_seen.add(current_actor)
                continue

            has_approve = bool(APPROVE_RE.search(utterance))
            has_reject = bool(REJECT_RE.search(utterance))
            has_revise = bool(REVISE_RE.search(utterance))
            if not (has_approve or has_reject or has_revise):
                continue

            cue = _infer_cue_from_line(utterance)
            if has_revise and not has_reject and not has_approve:
                polarity = "revision"
                outcome = "revised"
            elif has_reject and not has_approve:
                polarity = "loss"
                outcome = "REJECT"
            elif has_approve and not has_reject:
                polarity = "win"
                outcome = "APPROVE"
            else:
                polarity = "revision"
                outcome = "CONDITIONAL_OVERRIDE"

            observations.append(
                Observation(
                    id=stable_id("obs_ops", f"{path.stem}_l{lineno}", lineno),
                    artifact_id=artifact.id,
                    span=f"line:{lineno}",
                    actor=current_actor,
                    cue=cue,
                    action=utterance[:180],
                    outcome=outcome,
                    polarity=polarity,
                )
            )

        artifact.extracted_signals["actors"] = sorted(actors_seen)
        return artifact, observations

    def _decompile_table(
        self, path: Path, case_dir: Path, delimiter: str = ","
    ) -> tuple[SourceArtifact, list[Observation]]:
        with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=delimiter)
            rows = list(reader)
            fieldnames = list(reader.fieldnames or [])

        numeric_cols: dict[str, list[float]] = {}
        for col in fieldnames:
            vals = [_to_float(row.get(col)) for row in rows]
            nums = [v for v in vals if v is not None]
            if nums and len(nums) >= max(1, len(rows) // 2):
                numeric_cols[col] = nums

        col_stats: dict[str, dict[str, float]] = {}
        for col, nums in numeric_cols.items():
            mean_val = statistics.mean(nums)
            std_val = statistics.pstdev(nums) if len(nums) > 1 else 0.0
            col_stats[col] = {
                "min": round(min(nums), 4),
                "max": round(max(nums), 4),
                "mean": round(mean_val, 4),
                "stdev": round(std_val, 4),
            }

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="tabular_ledger",
            metadata={"row_count": len(rows), "columns": fieldnames},
            excerpt=f"Table {path.name}: {len(rows)} rows, columns={', '.join(fieldnames[:8])}",
            extracted_signals={
                "numeric_stats": col_stats,
                "row_count": len(rows),
            },
        )

        observations: list[Observation] = []
        for idx, row in enumerate(rows, start=1):
            row_id = (
                row.get("quote_id")
                or row.get("job_id")
                or row.get("send_id")
                or row.get("id")
                or f"row_{idx}"
            )
            actor = str(
                row.get("approver")
                or row.get("estimator")
                or row.get("owner")
                or row.get("prospect")
                or row.get("actor")
                or "ledger_system"
            )
            decision = str(
                row.get("decision")
                or row.get("reply_status")
                or row.get("status")
                or row.get("outcome")
                or "recorded"
            ).strip()
            exception_flag = str(row.get("exception") or row.get("policy_exception") or "").strip().lower()
            explicit_cue = str(row.get("cue") or row.get("reason_code") or "").strip().lower()
            margin = _to_float(row.get("margin_pct") or row.get("gross_margin_pct") or row.get("margin"))
            deposit = _to_float(row.get("deposit_pct") or row.get("deposit"))

            cues_hit: list[str] = []
            if explicit_cue:
                cues_hit.append(explicit_cue)
            elif exception_flag in ("true", "yes", "1", "override"):
                cues_hit.append("policy_exception")
            elif deposit is not None and deposit < 30.0 and any(
                tok in decision.upper() for tok in ("REJECT", "DECLIN", "HOLD", "FAIL")
            ):
                cues_hit.append("low_deposit_rejection")
            elif margin is not None:
                stats = col_stats.get("margin_pct") or col_stats.get("gross_margin_pct") or col_stats.get("margin")
                if stats and stats["stdev"] > 0 and abs(margin - stats["mean"]) >= 1.2 * stats["stdev"]:
                    cues_hit.append("margin_variance")
                else:
                    cues_hit.append("margin_threshold")
            if not cues_hit:
                cues_hit.append("ledger_record")

            dec_upper = decision.upper()
            if any(
                tok in dec_upper
                for tok in (
                    "NO_REPLY",
                    "NOT_BOOKED",
                    "UNSUBSCRIB",
                    "BOUNCED",
                    "GHOSTED",
                    "REJECT",
                    "LOST",
                    "DECLIN",
                    "FAIL",
                    "HOLD",
                )
            ):
                polarity = "loss"
            elif any(
                tok in dec_upper
                for tok in (
                    "APPROV",
                    "WON",
                    "PASS",
                    "ACCEPT",
                    "BOOKED",
                    "REPLIED",
                    "POSITIVE_REPLY",
                    "CONVERTED",
                )
            ):
                polarity = "win"
            elif any(tok in dec_upper for tok in ("REVIS", "OVERRID", "ESCALAT")):
                polarity = "revision"
            else:
                polarity = "neutral"

            observations.append(
                Observation(
                    id=stable_id("obs_tbl", f"{path.stem}_{row_id}", idx),
                    artifact_id=artifact.id,
                    span=f"row:{idx} ({row_id})",
                    actor=actor,
                    cue=cues_hit[0],
                    action=f"margin={margin}, exception={exception_flag or 'none'}",
                    outcome=decision,
                    polarity=polarity,
                )
            )
        return artifact, observations

    def _decompile_ops_json(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact, list[Observation]]:
        data = json.loads(path.read_text(encoding="utf-8"))
        records = data if isinstance(data, list) else data.get("records") or data.get("messages") or [data]
        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="ops_json",
            metadata={"record_count": len(records)},
            excerpt=json.dumps(records[:1])[:300],
            extracted_signals={"record_count": len(records)},
        )
        observations: list[Observation] = []
        for idx, rec in enumerate(records, start=1):
            if not isinstance(rec, dict):
                continue
            actor = str(rec.get("actor") or rec.get("author") or "ops_user")
            cue = str(rec.get("cue") or "operational_event")
            action = str(rec.get("action") or rec.get("text") or json.dumps(rec)[:120])
            outcome = str(rec.get("outcome") or rec.get("decision") or "recorded")
            polarity = rec.get("polarity") if rec.get("polarity") in ("win", "loss", "neutral", "revision") else "neutral"
            observations.append(
                Observation(
                    id=stable_id("obs_ojson", f"{path.stem}", idx),
                    artifact_id=artifact.id,
                    span=f"record:{idx}",
                    actor=actor,
                    cue=cue,
                    action=action[:180],
                    outcome=outcome,
                    polarity=polarity,
                )
            )
        return artifact, observations

    def _decompile_before_after_pair(
        self, before_path: Path, after_path: Path, case_dir: Path
    ) -> tuple[list[SourceArtifact], list[Observation]]:
        before_text = before_path.read_text(encoding="utf-8", errors="replace")
        after_text = after_path.read_text(encoding="utf-8", errors="replace")

        structural_diffs: list[dict[str, Any]] = []
        is_structured_diff = False
        if before_path.suffix.lower() == ".json" and after_path.suffix.lower() == ".json":
            before_obj = json.loads(before_text)
            after_obj = json.loads(after_text)
            if isinstance(before_obj, dict) and isinstance(after_obj, dict):
                is_structured_diff = True
                all_keys = sorted(set(before_obj) | set(after_obj))
                for key in all_keys:
                    old_val = before_obj.get(key)
                    new_val = after_obj.get(key)
                    if old_val != new_val:
                        structural_diffs.append(
                            {"field": key, "before": old_val, "after": new_val}
                        )
        else:
            diff_lines = list(
                difflib.unified_diff(
                    before_text.splitlines(),
                    after_text.splitlines(),
                    fromfile=before_path.name,
                    tofile=after_path.name,
                    lineterm="",
                )
            )
            for ln in diff_lines:
                if (ln.startswith("-") and not ln.startswith("---")) or (
                    ln.startswith("+") and not ln.startswith("+++")
                ):
                    structural_diffs.append({"diff_line": ln})

        before_art = self.build_artifact(
            adapter=self.name,
            path=before_path,
            case_dir=case_dir,
            kind="before_snapshot",
            metadata={"paired_with": after_path.name},
            excerpt=before_text[:300],
            extracted_signals={
                "diff_count": len(structural_diffs),
                "is_structured_diff": is_structured_diff,
            },
        )
        after_art = self.build_artifact(
            adapter=self.name,
            path=after_path,
            case_dir=case_dir,
            kind="after_revision",
            metadata={"paired_with": before_path.name},
            excerpt=after_text[:300],
            extracted_signals={
                "structural_diffs": structural_diffs,
                "is_structured_diff": is_structured_diff,
            },
        )

        observations: list[Observation] = []
        for idx, diff in enumerate(structural_diffs, start=1):
            if "field" in diff:
                cue = f"tacit_revision_{diff['field']}"
                action = f"changed {diff['field']}: {diff['before']!r} -> {diff['after']!r}"
            else:
                cue = "tacit_text_revision"
                action = diff["diff_line"][:180]
            observations.append(
                Observation(
                    id=stable_id("obs_diff", f"{after_path.stem}", idx),
                    artifact_id=after_art.id,
                    span=f"diff:{before_path.name}->{after_path.name}#{idx}",
                    actor="human_reviewer",
                    cue=cue,
                    action=action,
                    outcome="human_correction",
                    polarity="revision",
                )
            )
        return [before_art, after_art], observations


register_adapter(OpsBinaryAdapter())
