"""Base adapter protocol and registry for binary workflow decompilation."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Iterable

from engine.schema import Observation, SourceArtifact, sha256_file

IGNORED_DIRS: frozenset[str] = frozenset(
    {
        "out",
        "compiled",
        "__pycache__",
        ".git",
        ".pytest_cache",
        "node_modules",
    }
)

IGNORED_FILENAMES: frozenset[str] = frozenset(
    {
        "decision_graph.json",
        "replay_cases.json",
        "xref_report.json",
        "certificates.json",
        "replay_report.json",
        "pareto_report.json",
        "ingest_manifest.json",
    }
)


def iter_case_files(case_dir: Path) -> list[Path]:
    """Deterministically list candidate source files under case_dir."""
    root = Path(case_dir).resolve()
    files: list[Path] = []
    if not root.exists():
        return files
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if any(part in IGNORED_DIRS or part.startswith(".") for part in rel.parts[:-1]):
            continue
        if path.name in IGNORED_FILENAMES or path.name.startswith("."):
            continue
        files.append(path)
    return files


def relative_posix_path(path: Path, case_dir: Path) -> str:
    """Return stable POSIX-style path relative to case_dir."""
    return path.resolve().relative_to(Path(case_dir).resolve()).as_posix()


def stable_id(prefix: str, seed: str, index: int | None = None) -> str:
    """Generate a deterministic, human-readable ID."""
    clean = "".join(ch if ch.isalnum() else "_" for ch in seed.lower()).strip("_")
    while "__" in clean:
        clean = clean.replace("__", "_")
    clean = clean[:40] or "item"
    if index is None:
        return f"{prefix}_{clean}"
    return f"{prefix}_{clean}_{index:03d}"


class BinaryAdapter(ABC):
    """Abstract base class for pluggable workflow binary decompilers."""

    name: str = "base"
    description: str = ""

    @abstractmethod
    def can_handle(self, path: Path, case_dir: Path) -> bool:
        """Return True if this adapter should inspect the given file."""

    @abstractmethod
    def decompile_file(
        self, path: Path, case_dir: Path
    ) -> tuple[SourceArtifact | None, list[Observation]]:
        """Extract one SourceArtifact and zero or more Observations from path."""

    def decompile_case(
        self, case_dir: Path, files: list[Path]
    ) -> tuple[list[SourceArtifact], list[Observation]]:
        """Decompile all matching files in case_dir.

        Subclasses may override to perform cross-file analysis (e.g. before/after pairs).
        """
        artifacts: list[SourceArtifact] = []
        observations: list[Observation] = []
        for path in files:
            if self.can_handle(path, case_dir):
                artifact, obs = self.decompile_file(path, case_dir)
                if artifact is not None:
                    artifacts.append(artifact)
                observations.extend(obs)
        return artifacts, observations

    @staticmethod
    def build_artifact(
        *,
        adapter: str,
        path: Path,
        case_dir: Path,
        kind: str,
        metadata: dict | None = None,
        excerpt: str = "",
        extracted_signals: dict | None = None,
        artifact_id: str | None = None,
    ) -> SourceArtifact:
        rel = relative_posix_path(path, case_dir)
        return SourceArtifact(
            id=artifact_id or stable_id("art", rel),
            adapter=adapter,
            path=rel,
            sha256=sha256_file(path),
            kind=kind,
            metadata=metadata or {},
            excerpt=excerpt[:400],
            extracted_signals=extracted_signals or {},
        )


ADAPTER_REGISTRY: dict[str, BinaryAdapter] = {}


def register_adapter(adapter: BinaryAdapter) -> BinaryAdapter:
    """Register a BinaryAdapter instance by its unique name."""
    if not adapter.name or adapter.name == "base":
        raise ValueError("Adapter must declare a non-empty unique `name`.")
    ADAPTER_REGISTRY[adapter.name] = adapter
    return adapter


def get_adapter(name: str) -> BinaryAdapter:
    """Lookup a registered adapter by name."""
    if name not in ADAPTER_REGISTRY:
        raise KeyError(
            f"Unknown adapter {name!r}. Registered: {sorted(ADAPTER_REGISTRY)}"
        )
    return ADAPTER_REGISTRY[name]


def list_adapters() -> list[str]:
    """Return sorted registered adapter names."""
    return sorted(ADAPTER_REGISTRY)


def decompile_directory(
    case_dir: Path | str,
    adapters: Iterable[str] | None = None,
) -> tuple[list[SourceArtifact], list[Observation]]:
    """Run selected (or all registered) adapters over a case directory.

    Returns deduplicated `(artifacts, observations)` ordered deterministically.
    """
    root = Path(case_dir).resolve()
    files = iter_case_files(root)

    if adapters is None:
        selected = [ADAPTER_REGISTRY[name] for name in sorted(ADAPTER_REGISTRY)]
    else:
        selected = [get_adapter(name) for name in adapters]

    all_artifacts: list[SourceArtifact] = []
    all_observations: list[Observation] = []
    seen_art_ids: set[str] = set()
    seen_obs_ids: set[str] = set()

    for adapter in selected:
        artifacts, observations = adapter.decompile_case(root, files)
        for art in artifacts:
            if art.id not in seen_art_ids:
                seen_art_ids.add(art.id)
                all_artifacts.append(art)
        for obs in observations:
            if obs.id not in seen_obs_ids:
                seen_obs_ids.add(obs.id)
                all_observations.append(obs)

    return all_artifacts, all_observations
