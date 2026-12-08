"""Course Binary Decompiler Adapter.

Bridges existing `course-extractor` packages and structured lesson folders
(`.md`, `.json`, `.vtt`/`.srt` captions) into the canonical `SourceArtifact`
and `Observation` schema.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

from engine.adapters.base import BinaryAdapter, register_adapter, stable_id
from engine.schema import Observation, SourceArtifact

DECISION_CUE_RE = re.compile(
    r"\b(if\s+you\s+see|when\s+you\s+notice|check\s+whether|never\s+|always\s+|"
    r"rule\s+of\s+thumb|stop\s+and|reject\s+if|revise\s+when|only\s+approve)\b",
    re.IGNORECASE,
)
VTT_TIME_RE = re.compile(r"(\d{2}:\d{2}:\d{2}[.,]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[.,]\d{3})")


class CourseBinaryAdapter(BinaryAdapter):
    """Decompile course-extractor bundles, lesson markdown, and caption tracks."""

    name = "course_binary"
    description = (
        "Bridges course-extractor packages, structured lesson Markdown/JSON, "
        "and WebVTT/SRT captions into canonical workflow observations."
    )

    def can_handle(self, path: Path, case_dir: Path) -> bool:
        suffix = path.suffix.lower()
        tokens = set(re.split(r"[^a-z0-9]+", path.stem.lower()))
        parts = {p.lower() for p in path.parts}
        if suffix in (".vtt", ".srt"):
            return True
        if tokens & {"lesson", "lessons", "module", "modules", "course", "manifest", "package"}:
            return suffix in (".md", ".json", ".txt")
        if parts & {"lessons", "modules", "course", "captions"}:
            return suffix in (".md", ".json", ".txt", ".vtt", ".srt")
        return False

    def decompile_file(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact | None, list[Observation]]:
        suffix = path.suffix.lower()
        if suffix in (".vtt", ".srt"):
            return self._decompile_captions(path, case_dir)
        if suffix == ".json":
            return self._decompile_course_json(path, case_dir)
        if suffix in (".md", ".txt"):
            return self._decompile_lesson_md(path, case_dir)
        return None, []

    def _decompile_lesson_md(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact, list[Observation]]:
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        headings = [ln.lstrip("#").strip() for ln in lines if ln.strip().startswith("#")]
        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="course_lesson_markdown",
            metadata={"headings": headings[:10], "line_count": len(lines)},
            excerpt=" | ".join(headings[:3]) or text[:240],
            extracted_signals={"headings": headings},
        )
        observations: list[Observation] = []
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            m = DECISION_CUE_RE.search(line)
            if not m:
                continue
            phrase = m.group(1).lower().replace(" ", "_")
            polarity = "loss" if any(k in line.lower() for k in ("never", "reject", "stop")) else "win"
            observations.append(
                Observation(
                    id=stable_id("obs_crs", f"{path.stem}_l{lineno}", lineno),
                    artifact_id=artifact.id,
                    span=f"lesson:{path.name}#L{lineno}",
                    actor="instructor",
                    cue=f"taught_{phrase}",
                    action=line[:180],
                    outcome="taught_decision_rule",
                    polarity=polarity,
                )
            )
        return artifact, observations

    def _decompile_course_json(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact, list[Observation]]:
        data = json.loads(path.read_text(encoding="utf-8"))
        lessons = data.get("lessons") or data.get("modules") or []
        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="course_package_json",
            metadata={
                "course_title": data.get("title") or data.get("course_title") or path.stem,
                "lesson_count": len(lessons),
            },
            excerpt=str(data.get("description") or f"Course package with {len(lessons)} lessons"),
            extracted_signals={"lesson_count": len(lessons)},
        )
        observations: list[Observation] = []
        for idx, lesson in enumerate(lessons, start=1):
            if not isinstance(lesson, dict):
                continue
            title = str(lesson.get("title") or f"lesson_{idx}")
            body = str(lesson.get("transcript") or lesson.get("summary") or lesson.get("content") or "")
            for match in DECISION_CUE_RE.finditer(body):
                start = max(0, match.start() - 25)
                end = min(len(body), match.end() + 120)
                snippet = " ".join(body[start:end].split())
                observations.append(
                    Observation(
                        id=stable_id("obs_cjson", f"{path.stem}_{idx}", len(observations) + 1),
                        artifact_id=artifact.id,
                        span=f"lesson:{title}",
                        actor="instructor",
                        cue="taught_" + match.group(1).lower().replace(" ", "_"),
                        action=snippet,
                        outcome="taught_decision_rule",
                        polarity="win",
                    )
                )
        return artifact, observations

    def _decompile_captions(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact, list[Observation]]:
        text = path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        artifact = self.build_artifact(
            adapter=self.name,
            path=path,
            case_dir=case_dir,
            kind="course_captions",
            metadata={"line_count": len(lines)},
            excerpt=" ".join(ln.strip() for ln in lines[:6] if ln.strip()),
            extracted_signals={},
        )
        observations: list[Observation] = []
        current_ts = "00:00:00"
        for idx, raw in enumerate(lines, start=1):
            line = raw.strip()
            tm = VTT_TIME_RE.search(line)
            if tm:
                current_ts = tm.group(1)
                continue
            if not line or line.isdigit() or line.upper().startswith("WEBVTT"):
                continue
            m = DECISION_CUE_RE.search(line)
            if m:
                observations.append(
                    Observation(
                        id=stable_id("obs_cap", f"{path.stem}", idx),
                        artifact_id=artifact.id,
                        span=f"caption:{current_ts}",
                        actor="instructor",
                        cue="taught_" + m.group(1).lower().replace(" ", "_"),
                        action=line[:180],
                        outcome="taught_decision_rule",
                        polarity="win",
                    )
                )
        return artifact, observations


register_adapter(CourseBinaryAdapter())
