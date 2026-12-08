"""Canonical typed contracts for the REA + NeurIPS Workflow Engine.

All data structures are pure Python 3.11+ dataclasses with deterministic
JSON serialization and deserialization (`to_dict` / `from_dict`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path
from typing import Any, Literal

Polarity = Literal["win", "loss", "neutral", "revision"]
PredicateOp = Literal[
    "eq",
    "neq",
    "gt",
    "gte",
    "lt",
    "lte",
    "in",
    "contains",
    "regex",
    "exists",
]
CertificateStatus = Literal["PROVEN", "UNPROVEN", "ABSTAIN"]
FalsificationStatus = Literal[
    "SURVIVED",
    "KILLED_SLOP",
    "ABSTAIN_NO_CONTRAST",
    "ABSTAIN_CAUSAL_LEAP",
]
CausalBridgeStatus = Literal[
    "VERIFIED",
    "CAUSAL_LEAP",
    "UNOBSERVED_HYPOTHESIS",
    "N/A",
]

VALID_POLARITIES: frozenset[str] = frozenset({"win", "loss", "neutral", "revision"})
VALID_OPS: frozenset[str] = frozenset(
    {"eq", "neq", "gt", "gte", "lt", "lte", "in", "contains", "regex", "exists"}
)
VALID_CERT_STATUSES: frozenset[str] = frozenset({"PROVEN", "UNPROVEN", "ABSTAIN"})
VALID_FALSIFICATION_STATUSES: frozenset[str] = frozenset(
    {"SURVIVED", "KILLED_SLOP", "ABSTAIN_NO_CONTRAST", "ABSTAIN_CAUSAL_LEAP"}
)
VALID_CAUSAL_BRIDGE_STATUSES: frozenset[str] = frozenset(
    {"VERIFIED", "CAUSAL_LEAP", "UNOBSERVED_HYPOTHESIS", "N/A"}
)


def sha256_file(path: Path) -> str:
    """Compute hex SHA-256 digest of a file on disk."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_text(text: str) -> str:
    """Compute hex SHA-256 digest of UTF-8 text."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json(path: Path, payload: Any) -> Path:
    """Write deterministic formatted JSON to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=False, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return path


def read_json(path: Path) -> Any:
    """Load UTF-8 JSON from disk."""
    return json.loads(path.read_text(encoding="utf-8"))


@dataclass
class SourceArtifact:
    id: str
    adapter: str
    path: str
    sha256: str
    kind: str
    metadata: dict[str, Any] = field(default_factory=dict)
    excerpt: str = ""
    extracted_signals: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SourceArtifact:
        return cls(
            id=str(data["id"]),
            adapter=str(data["adapter"]),
            path=str(data["path"]),
            sha256=str(data["sha256"]),
            kind=str(data["kind"]),
            metadata=dict(data.get("metadata", {})),
            excerpt=str(data.get("excerpt", "")),
            extracted_signals=dict(data.get("extracted_signals", {})),
        )


@dataclass
class Observation:
    id: str
    artifact_id: str
    span: str
    actor: str
    cue: str
    action: str
    outcome: str
    polarity: Polarity = "neutral"

    def __post_init__(self) -> None:
        if self.polarity not in VALID_POLARITIES:
            raise ValueError(
                f"Invalid polarity {self.polarity!r}; expected one of {sorted(VALID_POLARITIES)}"
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Observation:
        return cls(
            id=str(data["id"]),
            artifact_id=str(data["artifact_id"]),
            span=str(data.get("span", "")),
            actor=str(data.get("actor", "unknown")),
            cue=str(data.get("cue", "")),
            action=str(data.get("action", "")),
            outcome=str(data.get("outcome", "")),
            polarity=data.get("polarity", "neutral"),
        )


@dataclass
class RulePredicate:
    field: str
    op: PredicateOp
    value: Any = None

    def __post_init__(self) -> None:
        if self.op not in VALID_OPS:
            raise ValueError(
                f"Invalid predicate op {self.op!r}; expected one of {sorted(VALID_OPS)}"
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> RulePredicate:
        return cls(
            field=str(data["field"]),
            op=data["op"],
            value=data.get("value"),
        )


@dataclass
class DecisionNode:
    id: str
    stage: str
    title: str
    question: str
    cues: list[str] = field(default_factory=list)
    predicates: list[RulePredicate] = field(default_factory=list)
    on_pass: str = "APPROVE"
    on_fail: str = "REJECT"
    on_abstain: str = "ESCALATE_OWNER"
    owner_required: bool = False
    evidence_ids: list[str] = field(default_factory=list)
    obligation: str = ""
    counterexample_check: str = ""
    confounder_check: str = ""
    counter_seam: str = ""
    mechanism_domain: str = ""
    weight: float = 1.0

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["predicates"] = [p.to_dict() for p in self.predicates]
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DecisionNode:
        raw_cues = data.get("cues", [])
        if not raw_cues and data.get("cue"):
            raw_cues = [data["cue"]]
        return cls(
            id=str(data["id"]),
            stage=str(data.get("stage", "stage-1")),
            title=str(data["title"]),
            question=str(data.get("question", "")),
            cues=[str(c) for c in raw_cues],
            predicates=[RulePredicate.from_dict(p) for p in data.get("predicates", [])],
            on_pass=str(data.get("on_pass", "APPROVE")),
            on_fail=str(data.get("on_fail", "REJECT")),
            on_abstain=str(data.get("on_abstain", "ESCALATE_OWNER")),
            owner_required=bool(data.get("owner_required", False)),
            evidence_ids=[str(e) for e in data.get("evidence_ids", [])],
            obligation=str(data.get("obligation", "")),
            counterexample_check=str(data.get("counterexample_check", "")),
            confounder_check=str(data.get("confounder_check", "")),
            counter_seam=str(data.get("counter_seam", "")),
            mechanism_domain=str(data.get("mechanism_domain", "")),
            weight=float(data.get("weight", 1.0)),
        )


@dataclass
class DecisionGraph:
    case_id: str
    domain: str
    version: str = "1.0.0"
    adapters_used: list[str] = field(default_factory=list)
    nodes: list[DecisionNode] = field(default_factory=list)
    artifacts: list[SourceArtifact] = field(default_factory=list)
    observations: list[Observation] = field(default_factory=list)

    def get_node(self, node_id: str) -> DecisionNode | None:
        for node in self.nodes:
            if node.id == node_id:
                return node
        return None

    def get_artifact(self, artifact_id: str) -> SourceArtifact | None:
        for artifact in self.artifacts:
            if artifact.id == artifact_id:
                return artifact
        return None

    def get_observation(self, obs_id: str) -> Observation | None:
        for obs in self.observations:
            if obs.id == obs_id:
                return obs
        return None

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "domain": self.domain,
            "version": self.version,
            "adapters_used": list(self.adapters_used),
            "nodes": [n.to_dict() for n in self.nodes],
            "artifacts": [a.to_dict() for a in self.artifacts],
            "observations": [o.to_dict() for o in self.observations],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DecisionGraph:
        return cls(
            case_id=str(data["case_id"]),
            domain=str(data.get("domain", "general")),
            version=str(data.get("version", "1.0.0")),
            adapters_used=[str(a) for a in data.get("adapters_used", [])],
            nodes=[DecisionNode.from_dict(n) for n in data.get("nodes", [])],
            artifacts=[SourceArtifact.from_dict(a) for a in data.get("artifacts", [])],
            observations=[Observation.from_dict(o) for o in data.get("observations", [])],
        )

    def save(self, path: Path) -> Path:
        return write_json(path, self.to_dict())

    @classmethod
    def load(cls, path: Path) -> DecisionGraph:
        return cls.from_dict(read_json(path))


@dataclass
class Contradiction:
    id: str
    kind: str
    severity: Literal["high", "medium", "low"]
    cue: str
    node_ids: list[str] = field(default_factory=list)
    observation_ids: list[str] = field(default_factory=list)
    actors: list[str] = field(default_factory=list)
    summary: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Contradiction:
        return cls(
            id=str(data["id"]),
            kind=str(data["kind"]),
            severity=data.get("severity", "high"),
            cue=str(data.get("cue", "")),
            node_ids=[str(n) for n in data.get("node_ids", [])],
            observation_ids=[str(o) for o in data.get("observation_ids", [])],
            actors=[str(a) for a in data.get("actors", [])],
            summary=str(data.get("summary", "")),
            details=dict(data.get("details", {})),
        )


@dataclass
class XrefReport:
    case_id: str
    cue_frequencies: dict[str, int] = field(default_factory=dict)
    decision_support_counts: dict[str, int] = field(default_factory=dict)
    outcome_lift: dict[str, dict[str, Any]] = field(default_factory=dict)
    cue_to_observations: dict[str, list[str]] = field(default_factory=dict)
    cue_to_nodes: dict[str, list[str]] = field(default_factory=dict)
    contradictions: list[Contradiction] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "cue_frequencies": dict(self.cue_frequencies),
            "decision_support_counts": dict(self.decision_support_counts),
            "outcome_lift": dict(self.outcome_lift),
            "cue_to_observations": dict(self.cue_to_observations),
            "cue_to_nodes": dict(self.cue_to_nodes),
            "contradictions": [c.to_dict() for c in self.contradictions],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> XrefReport:
        return cls(
            case_id=str(data["case_id"]),
            cue_frequencies={str(k): int(v) for k, v in data.get("cue_frequencies", {}).items()},
            decision_support_counts={
                str(k): int(v) for k, v in data.get("decision_support_counts", {}).items()
            },
            outcome_lift=dict(data.get("outcome_lift", {})),
            cue_to_observations=dict(data.get("cue_to_observations", {})),
            cue_to_nodes=dict(data.get("cue_to_nodes", {})),
            contradictions=[Contradiction.from_dict(c) for c in data.get("contradictions", [])],
        )


@dataclass
class Certificate:
    node_id: str
    status: CertificateStatus
    artifact_hashes: dict[str, str] = field(default_factory=dict)
    obligation_checked: bool = False
    counterexample_checked: bool = False
    reasons: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.status not in VALID_CERT_STATUSES:
            raise ValueError(
                f"Invalid certificate status {self.status!r}; expected one of {sorted(VALID_CERT_STATUSES)}"
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Certificate:
        return cls(
            node_id=str(data["node_id"]),
            status=data["status"],
            artifact_hashes={str(k): str(v) for k, v in data.get("artifact_hashes", {}).items()},
            obligation_checked=bool(data.get("obligation_checked", False)),
            counterexample_checked=bool(data.get("counterexample_checked", False)),
            reasons=[str(r) for r in data.get("reasons", [])],
        )


@dataclass
class CertificateReport:
    case_id: str
    proven_count: int
    unproven_count: int
    abstain_count: int
    certificates: list[Certificate] = field(default_factory=list)
    gate_passed: bool = False

    def by_node_id(self) -> dict[str, Certificate]:
        return {cert.node_id: cert for cert in self.certificates}

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "proven_count": self.proven_count,
            "unproven_count": self.unproven_count,
            "abstain_count": self.abstain_count,
            "gate_passed": self.gate_passed,
            "certificates": [c.to_dict() for c in self.certificates],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> CertificateReport:
        return cls(
            case_id=str(data["case_id"]),
            proven_count=int(data["proven_count"]),
            unproven_count=int(data["unproven_count"]),
            abstain_count=int(data["abstain_count"]),
            gate_passed=bool(data.get("gate_passed", False)),
            certificates=[Certificate.from_dict(c) for c in data.get("certificates", [])],
        )


@dataclass
class ReplayCase:
    case_id: str
    inputs: dict[str, Any]
    expected_decision: str
    expected_node_outcomes: dict[str, str] = field(default_factory=dict)
    actual_outcome_value: float | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReplayCase:
        val = data.get("actual_outcome_value")
        return cls(
            case_id=str(data["case_id"]),
            inputs=dict(data.get("inputs", {})),
            expected_decision=str(data["expected_decision"]),
            expected_node_outcomes={
                str(k): str(v) for k, v in data.get("expected_node_outcomes", {}).items()
            },
            actual_outcome_value=None if val is None else float(val),
            notes=str(data.get("notes", "")),
        )


@dataclass
class ReplayDiff:
    case_id: str
    predicted: str
    expected: str
    matched: bool
    abstained: bool
    failed_nodes: list[str] = field(default_factory=list)
    actionable_trace: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReplayDiff:
        return cls(
            case_id=str(data["case_id"]),
            predicted=str(data["predicted"]),
            expected=str(data["expected"]),
            matched=bool(data["matched"]),
            abstained=bool(data["abstained"]),
            failed_nodes=[str(n) for n in data.get("failed_nodes", [])],
            actionable_trace=dict(data.get("actionable_trace", {})),
        )


@dataclass
class ReplayReport:
    case_id: str
    total_cases: int
    matched_count: int
    abstained_count: int
    accuracy: float
    precision: float
    false_positive_rate: float
    abstention_rate: float
    coverage: float
    diffs: list[ReplayDiff] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "total_cases": self.total_cases,
            "matched_count": self.matched_count,
            "abstained_count": self.abstained_count,
            "accuracy": self.accuracy,
            "precision": self.precision,
            "false_positive_rate": self.false_positive_rate,
            "abstention_rate": self.abstention_rate,
            "coverage": self.coverage,
            "diffs": [d.to_dict() for d in self.diffs],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ReplayReport:
        return cls(
            case_id=str(data["case_id"]),
            total_cases=int(data["total_cases"]),
            matched_count=int(data["matched_count"]),
            abstained_count=int(data["abstained_count"]),
            accuracy=float(data["accuracy"]),
            precision=float(data["precision"]),
            false_positive_rate=float(data["false_positive_rate"]),
            abstention_rate=float(data["abstention_rate"]),
            coverage=float(data["coverage"]),
            diffs=[ReplayDiff.from_dict(d) for d in data.get("diffs", [])],
        )


@dataclass
class ParetoCandidate:
    candidate_id: str
    mutations: list[dict[str, Any]] = field(default_factory=list)
    accuracy: float = 0.0
    abstention_rate: float = 0.0
    false_positive_rate: float = 0.0
    complexity: int = 0
    is_pareto_optimal: bool = False
    graph_snapshot: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ParetoCandidate:
        return cls(
            candidate_id=str(data["candidate_id"]),
            mutations=list(data.get("mutations", [])),
            accuracy=float(data.get("accuracy", 0.0)),
            abstention_rate=float(data.get("abstention_rate", 0.0)),
            false_positive_rate=float(data.get("false_positive_rate", 0.0)),
            complexity=int(data.get("complexity", 0)),
            is_pareto_optimal=bool(data.get("is_pareto_optimal", False)),
            graph_snapshot=data.get("graph_snapshot"),
        )


@dataclass
class FalsificationVerdict:
    node_id: str
    title: str
    status: FalsificationStatus
    generality_risk: float = 0.0
    specificity_score: float = 1.0
    has_differential_contrast: bool = True
    contrast_summary: str = ""
    confounder_status: str = "checked"
    causal_bridge_status: CausalBridgeStatus = "VERIFIED"
    claimed_domain: str = ""
    observed_win_domains: list[str] = field(default_factory=list)
    slop_flags: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    remediation: str = ""

    def __post_init__(self) -> None:
        if self.status not in VALID_FALSIFICATION_STATUSES:
            raise ValueError(
                f"Invalid falsification status {self.status!r}; "
                f"expected one of {sorted(VALID_FALSIFICATION_STATUSES)}"
            )
        if self.causal_bridge_status not in VALID_CAUSAL_BRIDGE_STATUSES:
            raise ValueError(
                f"Invalid causal_bridge_status {self.causal_bridge_status!r}; "
                f"expected one of {sorted(VALID_CAUSAL_BRIDGE_STATUSES)}"
            )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FalsificationVerdict:
        return cls(
            node_id=str(data["node_id"]),
            title=str(data.get("title", "")),
            status=data["status"],
            generality_risk=float(data.get("generality_risk", 0.0)),
            specificity_score=float(data.get("specificity_score", 1.0)),
            has_differential_contrast=bool(data.get("has_differential_contrast", True)),
            contrast_summary=str(data.get("contrast_summary", "")),
            confounder_status=str(data.get("confounder_status", "checked")),
            causal_bridge_status=data.get("causal_bridge_status", "VERIFIED"),
            claimed_domain=str(data.get("claimed_domain", "")),
            observed_win_domains=[str(d) for d in data.get("observed_win_domains", [])],
            slop_flags=[str(f) for f in data.get("slop_flags", [])],
            reasons=[str(r) for r in data.get("reasons", [])],
            remediation=str(data.get("remediation", "")),
        )


@dataclass
class FalsificationReport:
    case_id: str
    survived_count: int
    killed_slop_count: int
    abstain_count: int
    slop_kill_rate: float
    gate_passed: bool
    verdicts: list[FalsificationVerdict] = field(default_factory=list)
    slop_kill_ledger: list[dict[str, Any]] = field(default_factory=list)
    causal_leap_count: int = 0

    def by_node_id(self) -> dict[str, FalsificationVerdict]:
        return {v.node_id: v for v in self.verdicts}

    def to_dict(self) -> dict[str, Any]:
        return {
            "case_id": self.case_id,
            "survived_count": self.survived_count,
            "killed_slop_count": self.killed_slop_count,
            "abstain_count": self.abstain_count,
            "causal_leap_count": self.causal_leap_count,
            "slop_kill_rate": self.slop_kill_rate,
            "gate_passed": self.gate_passed,
            "verdicts": [v.to_dict() for v in self.verdicts],
            "slop_kill_ledger": list(self.slop_kill_ledger),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FalsificationReport:
        return cls(
            case_id=str(data["case_id"]),
            survived_count=int(data["survived_count"]),
            killed_slop_count=int(data["killed_slop_count"]),
            abstain_count=int(data["abstain_count"]),
            causal_leap_count=int(data.get("causal_leap_count", 0)),
            slop_kill_rate=float(data.get("slop_kill_rate", 0.0)),
            gate_passed=bool(data.get("gate_passed", False)),
            verdicts=[FalsificationVerdict.from_dict(v) for v in data.get("verdicts", [])],
            slop_kill_ledger=list(data.get("slop_kill_ledger", [])),
        )
