"""Pluggable compiler emitter base class and registry."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Iterable

from engine.schema import (
    CertificateReport,
    DecisionGraph,
    FalsificationReport,
    ReplayCase,
    ReplayReport,
    XrefReport,
)


class CompilerEmitter(ABC):
    """Abstract base class for pluggable workflow compilation targets."""

    name: str = "base"
    description: str = ""

    @abstractmethod
    def emit(
        self,
        *,
        graph: DecisionGraph,
        cert_report: CertificateReport,
        replay_report: ReplayReport | None,
        xref_report: XrefReport | None,
        out_dir: Path,
        replay_cases: list[ReplayCase] | None = None,
        pareto_report: dict[str, Any] | None = None,
        falsification_report: FalsificationReport | None = None,
    ) -> list[Path]:
        """Emit target artifacts into `out_dir` and return all written file paths."""


EMITTER_REGISTRY: dict[str, CompilerEmitter] = {}


def register_emitter(emitter: CompilerEmitter) -> CompilerEmitter:
    """Register a CompilerEmitter instance by its unique name."""
    if not emitter.name or emitter.name == "base":
        raise ValueError("Emitter must declare a non-empty unique `name`.")
    EMITTER_REGISTRY[emitter.name] = emitter
    return emitter


def get_emitter(name: str) -> CompilerEmitter:
    """Lookup a registered compiler emitter by name."""
    if name not in EMITTER_REGISTRY:
        raise KeyError(
            f"Unknown compiler emitter {name!r}. Registered: {sorted(EMITTER_REGISTRY)}"
        )
    return EMITTER_REGISTRY[name]


def list_emitters() -> list[str]:
    """Return sorted registered emitter names."""
    return sorted(EMITTER_REGISTRY)


def compile_graph(
    graph: DecisionGraph,
    cert_report: CertificateReport,
    replay_report: ReplayReport | None,
    xref_report: XrefReport | None,
    out_dir: Path | str,
    emitters: Iterable[str] | None = None,
    *,
    replay_cases: list[ReplayCase] | None = None,
    pareto_report: dict[str, Any] | None = None,
    falsification_report: FalsificationReport | None = None,
) -> dict[str, list[Path]]:
    """Run selected (or all registered) compiler emitters and return written paths."""
    target_dir = Path(out_dir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    if emitters is None:
        selected = [EMITTER_REGISTRY[name] for name in sorted(EMITTER_REGISTRY)]
    else:
        selected = [get_emitter(name) for name in emitters]

    emitted: dict[str, list[Path]] = {}
    for emitter in selected:
        paths = emitter.emit(
            graph=graph,
            cert_report=cert_report,
            replay_report=replay_report,
            xref_report=xref_report,
            out_dir=target_dir,
            replay_cases=replay_cases,
            pareto_report=pareto_report,
            falsification_report=falsification_report,
        )
        emitted[emitter.name] = paths
    return emitted
