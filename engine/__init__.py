"""REA + NeurIPS Workflow Reverse-Engineering Engine.

A zero-dependency Python 3.11+ workflow decompilation, cross-reference,
formal claim-obligation-certificate verification, shadow replay, Pareto
trace optimization, and multi-target compilation engine.
"""

from __future__ import annotations

__version__ = "1.1.0"

from engine.falsifier import (
    falsify_graph,
    infer_node_mechanism_domain,
    infer_observation_evidence_domain,
    prune_killed_slop,
)
from engine.schema import (
    CausalBridgeStatus,
    Certificate,
    CertificateReport,
    Contradiction,
    DecisionGraph,
    DecisionNode,
    FalsificationReport,
    FalsificationStatus,
    FalsificationVerdict,
    Observation,
    ParetoCandidate,
    ReplayCase,
    ReplayDiff,
    ReplayReport,
    RulePredicate,
    SourceArtifact,
    XrefReport,
)

__all__ = [
    "__version__",
    "CausalBridgeStatus",
    "Certificate",
    "CertificateReport",
    "Contradiction",
    "DecisionGraph",
    "DecisionNode",
    "FalsificationReport",
    "FalsificationStatus",
    "FalsificationVerdict",
    "Observation",
    "ParetoCandidate",
    "ReplayCase",
    "ReplayDiff",
    "ReplayReport",
    "RulePredicate",
    "SourceArtifact",
    "XrefReport",
    "falsify_graph",
    "infer_node_mechanism_domain",
    "infer_observation_evidence_domain",
    "prune_killed_slop",
]
