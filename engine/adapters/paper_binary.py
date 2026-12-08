"""Frontier Paper -> Weapon Binary Decompiler Adapter.

Decompiles NeurIPS / ICLR / arXiv papers, ablation tables, and benchmark logs
into deployable invariants while separating real algorithmic lift from academic
math theatre:
- Ablation Tables (`ablations*.csv`, `ablations*.json`, `benchmarks*.json`):
  Measures `with_component - without_component` delta to classify every module
  as `ablation_load_bearing` (`win`) vs `ablation_negligible_theatre` (`loss`,
  which Reviewer-2 Falsifier automatically kills as `KILLED_SLOP`).
- Paper Specs / ArXiv Text (`paper*.md`, `paper*.txt`, `arxiv*.json`,
  `method*.md`, `limitations*.md`):
  Extracts concrete algorithmic steps, hidden assumptions & failure modes
  (`hidden_assumption_fragility` [`revision`]), and reproducibility red flags
  (`reproducibility_gap` [`loss`] vs `reproducible_artifact` [`win`]).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
import re
from typing import Any

from engine.adapters.base import BinaryAdapter, register_adapter, stable_id
from engine.schema import Observation, SourceArtifact

PAPER_TOKENS: frozenset[str] = frozenset(
    {
        "paper",
        "arxiv",
        "ablation",
        "ablations",
        "benchmark",
        "benchmarks",
        "method",
        "limitations",
        "neurips",
        "iclr",
        "icml",
    }
)

ASSUMPTION_RE = re.compile(
    r"\b(assume[sd]?|assuming|requires?\s+(?:an?\s+)?(?:oracle|labeled|gold|clean)|"
    r"only\s+evaluated\s+on|synthetic[- ]only|degrades?\s+when|fails?\s+when|"
    r"limitation|out[- ]of[- ]distribution|does\s+not\s+handle|sensitive\s+to)\b",
    re.IGNORECASE,
)

ALGO_STEP_RE = re.compile(
    r"^\s*(?:step\s+\d+|algorithm\s+\d+|\d+\.\s+|-\s+\*\*(?:gate|stage|step|verifier|filter|rule))",
    re.IGNORECASE,
)

CODE_URL_RE = re.compile(r"https?://(?:github\.com|gitlab\.com|huggingface\.co)/[^\s)\"'>]+", re.IGNORECASE)


def _to_float(raw: Any) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return float(raw)
    cleaned = re.sub(r"[^0-9.\-]", "", str(raw))
    try:
        return float(cleaned) if cleaned else None
    except ValueError:
        return None


class PaperBinaryAdapter(BinaryAdapter):
    """Decompile ML papers, ablation tables, and benchmarks into deployable contracts."""

    name = "paper_binary"
    description = (
        "Decompiles frontier ML papers & ablation tables: separates load-bearing "
        "algorithmic components from cosmetic math theatre, extracts hidden assumptions, "
        "and audits reproducibility."
    )

    def can_handle(self, path: Path, case_dir: Path) -> bool:
        suffix = path.suffix.lower()
        tokens = set(re.split(r"[^a-z0-9]+", path.stem.lower()))
        if not (tokens & PAPER_TOKENS):
            return False
        return suffix in (".md", ".txt", ".json", ".csv")

    def decompile_file(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact | None, list[Observation]]:
        suffix = path.suffix.lower()
        tokens = set(re.split(r"[^a-z0-9]+", path.stem.lower()))
        if tokens & {"ablation", "ablations", "benchmark", "benchmarks"}:
            return self._decompile_ablations(path, case_dir, suffix)
        return self._decompile_paper_doc(path, case_dir, suffix)

    def _decompile_ablations(
        self, path: Path, case_dir: Path, suffix: str
    ) -> tuple[SourceArtifact, list[Observation]]:
        rows: list[dict[str, Any]] = []
        if suffix == ".csv":
            with path.open("r", encoding="utf-8", errors="replace", newline="") as f:
                rows = list(csv.DictReader(f))
        elif suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            rows = data if isinstance(data, list) else data.get("ablations", data.get("results", []))

        load_bearing: list[dict[str, Any]] = []
        cosmetic_theatre: list[dict[str, Any]] = []
        observations: list[Observation] = []

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="paper_ablation_table",
            metadata={"row_count": len(rows)},
            excerpt=f"Ablation table ({len(rows)} components)",
            extracted_signals={},
        )

        for idx, row in enumerate(rows, start=1):
            comp = str(row.get("component") or row.get("module") or row.get("variant") or f"comp_{idx}")
            full = _to_float(row.get("full_score") or row.get("with_score"))
            without = _to_float(row.get("without_score") or row.get("ablated_score"))
            explicit_delta = _to_float(row.get("delta") or row.get("delta_pct") or row.get("lift"))
            if explicit_delta is not None:
                delta = explicit_delta
            elif full is not None and without is not None:
                delta = round(full - without, 4)
            else:
                delta = 0.0

            # Normalize scale: if scores are 0..1 treat >=0.02 as load-bearing; if 0..100 treat >=2.0 pp
            is_unit_scale = (full is not None and full <= 1.05) and (without is not None and without <= 1.05)
            load_thresh = 0.02 if is_unit_scale else 2.0
            theatre_thresh = 0.005 if is_unit_scale else 0.5

            latency_ms = _to_float(row.get("latency_overhead_ms") or row.get("latency_ms"))
            seeds = _to_float(row.get("seeds") or row.get("num_seeds"))
            entry = {
                "component": comp,
                "delta": delta,
                "full_score": full,
                "without_score": without,
                "latency_overhead_ms": latency_ms,
                "seeds": int(seeds) if seeds is not None else None,
            }

            if delta >= load_thresh:
                load_bearing.append(entry)
                cue = "ablation_load_bearing"
                polarity = "win"
                outcome = f"load_bearing_lift (+{delta}{'pts' if not is_unit_scale else ''})"
            elif delta <= theatre_thresh:
                cosmetic_theatre.append(entry)
                cue = "ablation_negligible_theatre"
                polarity = "loss"
                outcome = f"negligible_or_negative_lift ({delta:+.4g}) — candidate math theatre"
            else:
                cue = "ablation_marginal_effect"
                polarity = "neutral"
                outcome = f"marginal_lift ({delta:+.4g})"

            observations.append(
                Observation(
                    id=stable_id("obs_pabl", f"{path.stem}_{comp}", idx),
                    artifact_id=artifact.id,
                    span=f"ablation:{comp}",
                    actor="ablation_evaluator",
                    cue=cue,
                    action=f"full={full}; without={without}; delta={delta}; latency_ms={latency_ms}; seeds={entry['seeds']}",
                    outcome=outcome,
                    polarity=polarity,
                )
            )

        artifact.extracted_signals = {
            "component_count": len(rows),
            "load_bearing_components": load_bearing,
            "cosmetic_theatre_components": cosmetic_theatre,
        }
        artifact.excerpt = (
            f"Ablations ({len(rows)}): {len(load_bearing)} load-bearing vs "
            f"{len(cosmetic_theatre)} negligible/math-theatre"
        )
        return artifact, observations

    def _decompile_paper_doc(
        self, path: Path, case_dir: Path, suffix: str
    ) -> tuple[SourceArtifact, list[Observation]]:
        meta: dict[str, Any] = {}
        if suffix == ".json":
            data = json.loads(path.read_text(encoding="utf-8"))
            title = str(data.get("title") or path.stem)
            text = "\n".join(
                str(data.get(k, ""))
                for k in ("title", "abstract", "method", "algorithm", "limitations", "body")
                if data.get(k)
            )
            meta = {
                "title": title,
                "venue": data.get("venue", ""),
                "year": data.get("year", ""),
                "has_code_repo": bool(data.get("code_url") or CODE_URL_RE.search(text)),
                "has_real_world_eval": bool(data.get("real_world_eval", False)),
            }
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
            first_h1 = next(
                (ln.lstrip("# ").strip() for ln in text.splitlines() if ln.strip().startswith("#")),
                path.stem,
            )
            meta = {
                "title": first_h1,
                "has_code_repo": bool(CODE_URL_RE.search(text)),
                "has_real_world_eval": bool(
                    re.search(r"\b(?:production|real[- ]world|enterprise|field\s+eval|live\s+traffic)\b", text, re.IGNORECASE)
                ),
            }

        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        algo_steps = [ln for ln in lines if ALGO_STEP_RE.match(ln)]
        assumption_lines = [ln for ln in lines if ASSUMPTION_RE.search(ln)]
        code_urls = sorted({m.group(0) for m in CODE_URL_RE.finditer(text)})
        has_variance = bool(re.search(r"(?:±|\+/-|\bstd\b|\bci\b|confidence\s+interval|\bseeds?\b)", text, re.IGNORECASE))

        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="paper_specification",
            metadata=meta,
            excerpt=(
                f"Paper '{meta.get('title', path.stem)}': {len(algo_steps)} method steps, "
                f"{len(assumption_lines)} hidden assumptions/limitations, code={bool(code_urls or meta.get('has_code_repo'))}"
            ),
            extracted_signals={
                "algo_step_count": len(algo_steps),
                "algo_steps": algo_steps[:15],
                "assumption_count": len(assumption_lines),
                "assumptions": assumption_lines[:15],
                "code_urls": code_urls,
                "has_variance_reporting": has_variance,
                "has_real_world_eval": meta.get("has_real_world_eval", False),
            },
        )

        observations: list[Observation] = []
        for idx, step in enumerate(algo_steps[:10], start=1):
            observations.append(
                Observation(
                    id=stable_id("obs_palgo", path.stem, idx),
                    artifact_id=artifact.id,
                    span=f"method:step_{idx}",
                    actor="paper_author",
                    cue="executable_method_step",
                    action=step[:140],
                    outcome="candidate_deployable_mechanism",
                    polarity="win",
                )
            )
        for idx, asm in enumerate(assumption_lines[:10], start=1):
            observations.append(
                Observation(
                    id=stable_id("obs_pasm", path.stem, idx),
                    artifact_id=artifact.id,
                    span=f"assumption:{idx}",
                    actor="reviewer_2",
                    cue="hidden_assumption_fragility",
                    action=asm[:140],
                    outcome="deployment_boundary_constraint",
                    polarity="revision",
                )
            )

        repro_ok = bool(code_urls or meta.get("has_code_repo")) and has_variance
        observations.append(
            Observation(
                id=stable_id("obs_prepro", path.stem, 1),
                artifact_id=artifact.id,
                span="paper:reproducibility_audit",
                actor="reviewer_2",
                cue="reproducible_artifact" if repro_ok else "reproducibility_gap",
                action=f"code_urls={len(code_urls)}, has_variance={has_variance}, real_world_eval={meta.get('has_real_world_eval')}",
                outcome="verified_reproducible_baseline" if repro_ok else "unverified_paper_claim_risk",
                polarity="win" if repro_ok else "loss",
            )
        )
        return artifact, observations


register_adapter(PaperBinaryAdapter())
