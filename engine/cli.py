"""Single-entry CLI for the REA + NeurIPS Workflow Reverse-Engineering Engine.

Commands:
  python -m engine ingest <case_dir>
  python -m engine xref <case_dir>
  python -m engine verify <case_dir>
  python -m engine falsify <case_dir>
  python -m engine replay <case_dir>
  python -m engine optimize <case_dir>
  python -m engine compile <case_dir>
  python -m engine run-all <case_dir> [--apply-best] [--prune-slop]
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from engine.adapters import decompile_directory, list_adapters
from engine.certificates import save_certificate_report, verify_graph
from engine.compilers import compile_graph, list_emitters
from engine.falsifier import (
    falsify_graph,
    prune_killed_slop,
    save_falsification_report,
)
from engine.optimizer import (
    DSPyGEPABackend,
    ParetoTraceOptimizer,
    save_pareto_report,
)
from engine.replay import load_replay_cases, run_replay, save_replay_report
from engine.schema import (
    CertificateReport,
    DecisionGraph,
    FalsificationReport,
    ReplayReport,
    XrefReport,
    read_json,
    write_json,
)
from engine.xref import build_xref, save_xref_report


def _out_dir(case_dir: Path) -> Path:
    path = case_dir / "out"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _compiled_dir(case_dir: Path, custom_out: str | None = None) -> Path:
    path = Path(custom_out).resolve() if custom_out else (case_dir / "compiled")
    path.mkdir(parents=True, exist_ok=True)
    return path


def _load_or_build_graph(case_dir: Path, adapters: list[str] | None = None) -> DecisionGraph:
    """Load decision_graph.json if present; otherwise build from decompiled artifacts."""
    graph_path = case_dir / "decision_graph.json"
    if graph_path.exists():
        return DecisionGraph.load(graph_path)
    out_graph_path = case_dir / "out" / "decision_graph.json"
    if out_graph_path.exists():
        return DecisionGraph.load(out_graph_path)
    artifacts, observations = decompile_directory(case_dir, adapters=adapters)
    return DecisionGraph(
        case_id=case_dir.name,
        domain="discovered",
        version="0.1.0",
        adapters_used=sorted({a.adapter for a in artifacts}),
        nodes=[],
        artifacts=artifacts,
        observations=observations,
    )


def cmd_ingest(case_dir: Path, adapters: list[str] | None = None) -> dict[str, Any]:
    artifacts, observations = decompile_directory(case_dir, adapters=adapters)
    adapters_used = sorted({a.adapter for a in artifacts})
    manifest = {
        "case_id": case_dir.name,
        "adapters_used": adapters_used,
        "artifact_count": len(artifacts),
        "observation_count": len(observations),
        "artifacts": [a.to_dict() for a in artifacts],
        "observations": [o.to_dict() for o in observations],
    }
    manifest_path = write_json(_out_dir(case_dir) / "ingest_manifest.json", manifest)

    # If no authored decision_graph.json exists yet, emit a starter graph into out/
    if not (case_dir / "decision_graph.json").exists():
        starter = DecisionGraph(
            case_id=case_dir.name,
            domain="discovered",
            version="0.1.0",
            adapters_used=adapters_used,
            nodes=[],
            artifacts=artifacts,
            observations=observations,
        )
        starter.save(_out_dir(case_dir) / "decision_graph.json")

    return {
        "stage": "ingest",
        "case_id": case_dir.name,
        "adapters_used": adapters_used,
        "artifact_count": len(artifacts),
        "observation_count": len(observations),
        "manifest_path": str(manifest_path),
    }


def cmd_xref(case_dir: Path, graph: DecisionGraph | None = None) -> tuple[XrefReport, Path]:
    g = graph or _load_or_build_graph(case_dir)
    report = build_xref(g)
    out_path = save_xref_report(report, _out_dir(case_dir) / "xref_report.json")
    return report, out_path


def cmd_verify(
    case_dir: Path,
    graph: DecisionGraph | None = None,
    xref_report: XrefReport | None = None,
) -> tuple[CertificateReport, Path]:
    g = graph or _load_or_build_graph(case_dir)
    if xref_report is None:
        xref_path = _out_dir(case_dir) / "xref_report.json"
        xref_report = XrefReport.from_dict(read_json(xref_path)) if xref_path.exists() else build_xref(g)
    cert_report = verify_graph(g, case_dir, xref_report=xref_report)
    out_path = save_certificate_report(cert_report, _out_dir(case_dir) / "certificates.json")
    return cert_report, out_path


def cmd_falsify(
    case_dir: Path,
    graph: DecisionGraph | None = None,
    *,
    write_report: bool = True,
) -> tuple[FalsificationReport, Path | None]:
    g = graph or _load_or_build_graph(case_dir)
    report = falsify_graph(g)
    if not write_report:
        return report, None
    out_path = save_falsification_report(report, _out_dir(case_dir) / "falsification_report.json")
    return report, out_path


def cmd_replay(
    case_dir: Path,
    graph: DecisionGraph | None = None,
    cert_report: CertificateReport | None = None,
    enforce_certificates: bool = True,
) -> tuple[ReplayReport | None, list[Any], Path | None]:
    replay_path = case_dir / "replay_cases.json"
    if not replay_path.exists():
        return None, [], None
    g = graph or _load_or_build_graph(case_dir)
    cases = load_replay_cases(replay_path)
    if cert_report is None:
        cert_path = _out_dir(case_dir) / "certificates.json"
        if cert_path.exists():
            cert_report = CertificateReport.from_dict(read_json(cert_path))
    report = run_replay(
        g,
        cases,
        certificate_report=cert_report,
        enforce_certificates=enforce_certificates,
    )
    out_path = save_replay_report(report, _out_dir(case_dir) / "replay_report.json")
    return report, cases, out_path


def cmd_optimize(
    case_dir: Path,
    graph: DecisionGraph | None = None,
    cert_report: CertificateReport | None = None,
    replay_report: ReplayReport | None = None,
    replay_cases: list[Any] | None = None,
    enforce_certificates: bool = True,
    backend: str = "deterministic",
) -> tuple[dict[str, Any] | None, Path | None]:
    replay_path = case_dir / "replay_cases.json"
    cases = replay_cases if replay_cases is not None else (
        load_replay_cases(replay_path) if replay_path.exists() else []
    )
    if not cases:
        return None, None
    g = graph or _load_or_build_graph(case_dir)
    if cert_report is None:
        cert_path = _out_dir(case_dir) / "certificates.json"
        if cert_path.exists():
            cert_report = CertificateReport.from_dict(read_json(cert_path))

    if backend == "dspy_gepa":
        opt = DSPyGEPABackend()
        result = opt.optimize(g, cases, baseline_report=replay_report, certificate_report=cert_report)
    else:
        opt = ParetoTraceOptimizer()
        result = opt.optimize(
            g,
            cases,
            baseline_report=replay_report,
            certificate_report=cert_report,
            enforce_certificates=enforce_certificates,
        )
    out_path = save_pareto_report(result, _out_dir(case_dir) / "pareto_report.json")
    return result, out_path


def cmd_compile(
    case_dir: Path,
    graph: DecisionGraph | None = None,
    cert_report: CertificateReport | None = None,
    replay_report: ReplayReport | None = None,
    xref_report: XrefReport | None = None,
    replay_cases: list[Any] | None = None,
    pareto_report: dict[str, Any] | None = None,
    falsification_report: FalsificationReport | None = None,
    emitters: list[str] | None = None,
    out_dir: str | None = None,
) -> dict[str, list[str]]:
    g = graph or _load_or_build_graph(case_dir)
    out_meta = _out_dir(case_dir)

    if xref_report is None:
        xp = out_meta / "xref_report.json"
        xref_report = XrefReport.from_dict(read_json(xp)) if xp.exists() else build_xref(g)
    if cert_report is None:
        cp = out_meta / "certificates.json"
        cert_report = (
            CertificateReport.from_dict(read_json(cp))
            if cp.exists()
            else verify_graph(g, case_dir, xref_report=xref_report)
        )
    if falsification_report is None:
        fp = out_meta / "falsification_report.json"
        falsification_report = (
            FalsificationReport.from_dict(read_json(fp))
            if fp.exists()
            else falsify_graph(g)
        )
    if replay_cases is None and (case_dir / "replay_cases.json").exists():
        replay_cases = load_replay_cases(case_dir / "replay_cases.json")
    if replay_report is None:
        rp = out_meta / "replay_report.json"
        if rp.exists():
            replay_report = ReplayReport.from_dict(read_json(rp))
        elif replay_cases:
            replay_report = run_replay(g, replay_cases, certificate_report=cert_report)
    if pareto_report is None:
        pp = out_meta / "pareto_report.json"
        if pp.exists():
            pareto_report = read_json(pp)

    emitted = compile_graph(
        g,
        cert_report,
        replay_report,
        xref_report,
        _compiled_dir(case_dir, out_dir),
        emitters=emitters,
        replay_cases=replay_cases,
        pareto_report=pareto_report,
        falsification_report=falsification_report,
    )
    return {k: [str(p) for p in v] for k, v in emitted.items()}


def run_all(
    case_dir: Path,
    *,
    adapters: list[str] | None = None,
    emitters: list[str] | None = None,
    apply_best: bool = False,
    prune_slop: bool = False,
    out_dir: str | None = None,
) -> dict[str, Any]:
    ingest_res = cmd_ingest(case_dir, adapters=adapters)
    graph = _load_or_build_graph(case_dir, adapters=adapters)
    xref_report, xref_path = cmd_xref(case_dir, graph=graph)
    cert_report, cert_path = cmd_verify(case_dir, graph=graph, xref_report=xref_report)
    fals_report, fals_path = cmd_falsify(case_dir, graph=graph)

    working_graph = prune_killed_slop(graph, fals_report) if prune_slop else graph
    working_cert = (
        verify_graph(working_graph, case_dir, xref_report=build_xref(working_graph))
        if prune_slop and fals_report.killed_slop_count > 0
        else cert_report
    )

    replay_report, replay_cases, replay_path = cmd_replay(
        case_dir, graph=working_graph, cert_report=working_cert
    )
    pareto_report, pareto_path = cmd_optimize(
        case_dir,
        graph=working_graph,
        cert_report=working_cert,
        replay_report=replay_report,
        replay_cases=replay_cases,
    )

    compiled_graph = working_graph
    compiled_replay = replay_report
    if apply_best and pareto_report and pareto_report.get("pareto_frontier"):
        best_snap = pareto_report["pareto_frontier"][0].get("graph_snapshot")
        if best_snap:
            compiled_graph = DecisionGraph.from_dict(best_snap)
            if replay_cases:
                compiled_replay = run_replay(
                    compiled_graph, replay_cases, certificate_report=working_cert
                )

    emitted = cmd_compile(
        case_dir,
        graph=compiled_graph,
        cert_report=working_cert,
        replay_report=compiled_replay,
        xref_report=xref_report,
        replay_cases=replay_cases,
        pareto_report=pareto_report,
        falsification_report=fals_report,
        emitters=emitters,
        out_dir=out_dir,
    )

    return {
        "case_id": graph.case_id,
        "domain": graph.domain,
        "ingest": {
            "adapters_used": ingest_res["adapters_used"],
            "artifact_count": ingest_res["artifact_count"],
            "observation_count": ingest_res["observation_count"],
        },
        "xref": {
            "cues": len(xref_report.cue_frequencies),
            "contradictions": len(xref_report.contradictions),
            "report_path": str(xref_path),
        },
        "certificates": {
            "proven": working_cert.proven_count,
            "abstain": working_cert.abstain_count,
            "unproven": working_cert.unproven_count,
            "gate_passed": working_cert.gate_passed,
            "report_path": str(cert_path),
        },
        "falsifier": {
            "survived": fals_report.survived_count,
            "killed_slop": fals_report.killed_slop_count,
            "abstain_no_contrast": fals_report.abstain_count,
            "abstain_causal_leap": fals_report.causal_leap_count,
            "slop_kill_rate": fals_report.slop_kill_rate,
            "pruned_for_compile": bool(prune_slop and fals_report.killed_slop_count > 0),
            "gate_passed": fals_report.gate_passed,
            "report_path": str(fals_path),
        },
        "replay": (
            {
                "total_cases": replay_report.total_cases,
                "matched": replay_report.matched_count,
                "accuracy": replay_report.accuracy,
                "precision": replay_report.precision,
                "false_positive_rate": replay_report.false_positive_rate,
                "abstention_rate": replay_report.abstention_rate,
                "report_path": str(replay_path),
            }
            if replay_report is not None
            else None
        ),
        "optimize": (
            {
                "backend": pareto_report.get("backend"),
                "baseline_accuracy": pareto_report["baseline"]["accuracy"],
                "best_candidate_id": pareto_report["best_candidate_id"],
                "best_accuracy": pareto_report["best_metrics"]["accuracy"],
                "accuracy_delta": pareto_report["best_metrics"]["accuracy_delta"],
                "pareto_frontier_count": pareto_report["pareto_frontier_count"],
                "report_path": str(pareto_path),
            }
            if pareto_report is not None
            else None
        ),
        "compiled": emitted,
    }


def _print_summary_table(summary: dict[str, Any]) -> None:
    print(f"\n=== REA Pipeline Summary: {summary['case_id']} ({summary['domain']}) ===")
    ing = summary["ingest"]
    print(
        f"  Ingest       : {ing['artifact_count']} artifacts, "
        f"{ing['observation_count']} observations (adapters: {', '.join(ing['adapters_used']) or 'none'})"
    )
    xr = summary["xref"]
    print(f"  Xref         : {xr['cues']} cues, {xr['contradictions']} contradiction(s)")
    cert = summary["certificates"]
    print(
        f"  Certificates : {cert['proven']} PROVEN | {cert['abstain']} ABSTAIN | "
        f"{cert['unproven']} UNPROVEN (gate_passed={cert['gate_passed']})"
    )
    if summary.get("falsifier"):
        fl = summary["falsifier"]
        pruned_txt = " [slop pruned]" if fl.get("pruned_for_compile") else ""
        print(
            f"  Falsifier    : {fl['survived']} SURVIVED | {fl['killed_slop']} KILLED_SLOP | "
            f"{fl['abstain_no_contrast']} NO_CONTRAST | "
            f"{fl.get('abstain_causal_leap', 0)} CAUSAL_LEAP{pruned_txt}"
        )
    if summary.get("replay"):
        rp = summary["replay"]
        print(
            f"  Replay       : {rp['accuracy']*100:.1f}% accuracy ({rp['matched']}/{rp['total_cases']}), "
            f"FPR={rp['false_positive_rate']*100:.1f}%, Abstain={rp['abstention_rate']*100:.1f}%"
        )
    if summary.get("optimize"):
        op = summary["optimize"]
        print(
            f"  Optimize     : {op['baseline_accuracy']*100:.1f}% -> {op['best_accuracy']*100:.1f}% "
            f"(delta {op['accuracy_delta']*100:+.1f}%, frontier={op['pareto_frontier_count']}, "
            f"best={op['best_candidate_id']})"
        )
    emitted_count = sum(len(v) for v in summary["compiled"].values())
    print(
        f"  Compiled     : {emitted_count} artifacts across {', '.join(sorted(summary['compiled']))}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m engine",
        description="REA + NeurIPS Workflow Reverse-Engineering Engine CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_ingest = sub.add_parser("ingest", help="Decompile source artifacts in <case_dir>.")
    p_ingest.add_argument("case_dir", type=Path)
    p_ingest.add_argument("--adapters", nargs="*", choices=list_adapters(), default=None)
    p_ingest.add_argument("--json", action="store_true", dest="as_json")

    p_xref = sub.add_parser("xref", help="Build cross-reference index and detect contradictions.")
    p_xref.add_argument("case_dir", type=Path)
    p_xref.add_argument("--json", action="store_true", dest="as_json")

    p_verify = sub.add_parser("verify", help="Verify SHA-256 Claim-Obligation Certificates.")
    p_verify.add_argument("case_dir", type=Path)
    p_verify.add_argument("--json", action="store_true", dest="as_json")

    p_falsify = sub.add_parser("falsify", help="Run Reviewer-2 Adversarial Falsifier (Slop Killer & Gate 5 Causal-Bridge Audit).")
    p_falsify.add_argument("case_dir", type=Path)
    p_falsify.add_argument("--no-write", action="store_true", help="Run read-only diagnostic without writing out/falsification_report.json.")
    p_falsify.add_argument("--json", action="store_true", dest="as_json")

    p_replay = sub.add_parser("replay", help="Run blind shadow replay and generate actionable traces.")
    p_replay.add_argument("case_dir", type=Path)
    p_replay.add_argument("--json", action="store_true", dest="as_json")

    p_opt = sub.add_parser("optimize", help="Run Pareto trace optimizer over replay mismatches.")
    p_opt.add_argument("case_dir", type=Path)
    p_opt.add_argument("--backend", choices=["deterministic", "dspy_gepa"], default="deterministic")
    p_opt.add_argument("--json", action="store_true", dest="as_json")

    p_comp = sub.add_parser("compile", help="Compile DecisionGraph into evaluator, skill, and HTML canvas.")
    p_comp.add_argument("case_dir", type=Path)
    p_comp.add_argument("--emitters", nargs="*", choices=list_emitters(), default=None)
    p_comp.add_argument("--out-dir", default=None)
    p_comp.add_argument("--json", action="store_true", dest="as_json")

    p_all = sub.add_parser("run-all", help="Execute full ingest->xref->verify->falsify->replay->optimize->compile pipeline.")
    p_all.add_argument("case_dir", type=Path)
    p_all.add_argument("--adapters", nargs="*", choices=list_adapters(), default=None)
    p_all.add_argument("--emitters", nargs="*", choices=list_emitters(), default=None)
    p_all.add_argument("--apply-best", action="store_true", help="Compile the top Pareto-optimal candidate.")
    p_all.add_argument("--prune-slop", action="store_true", help="Excise KILLED_SLOP nodes before replay, optimization, and compilation.")
    p_all.add_argument("--out-dir", default=None)
    p_all.add_argument("--json", action="store_true", dest="as_json")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    case_dir = args.case_dir.resolve()
    if not case_dir.exists():
        print(f"Error: case_dir does not exist: {case_dir}", file=sys.stderr)
        return 2

    if args.command == "ingest":
        res = cmd_ingest(case_dir, adapters=args.adapters)
        print(json.dumps(res, indent=2))
        return 0

    if args.command == "xref":
        rep, path = cmd_xref(case_dir)
        out = {
            "case_id": rep.case_id,
            "cues": len(rep.cue_frequencies),
            "contradictions": len(rep.contradictions),
            "report_path": str(path),
        }
        print(json.dumps(out if not args.as_json else rep.to_dict(), indent=2))
        return 0

    if args.command == "verify":
        rep, path = cmd_verify(case_dir)
        out = rep.to_dict() if args.as_json else {
            "case_id": rep.case_id,
            "proven": rep.proven_count,
            "abstain": rep.abstain_count,
            "unproven": rep.unproven_count,
            "gate_passed": rep.gate_passed,
            "report_path": str(path),
        }
        print(json.dumps(out, indent=2))
        return 0 if rep.gate_passed else 1

    if args.command == "falsify":
        rep, path = cmd_falsify(case_dir, write_report=not args.no_write)
        out = rep.to_dict() if args.as_json else {
            "case_id": rep.case_id,
            "survived": rep.survived_count,
            "killed_slop": rep.killed_slop_count,
            "abstain_no_contrast": rep.abstain_count,
            "abstain_causal_leap": rep.causal_leap_count,
            "slop_kill_rate": rep.slop_kill_rate,
            "gate_passed": rep.gate_passed,
            "report_path": str(path) if path is not None else None,
        }
        print(json.dumps(out, indent=2))
        return 0 if rep.gate_passed else 1

    if args.command == "replay":
        rep, _, path = cmd_replay(case_dir)
        if rep is None:
            print(json.dumps({"error": "No replay_cases.json found."}, indent=2))
            return 1
        out = rep.to_dict() if args.as_json else {
            "case_id": rep.case_id,
            "total_cases": rep.total_cases,
            "matched": rep.matched_count,
            "accuracy": rep.accuracy,
            "false_positive_rate": rep.false_positive_rate,
            "abstention_rate": rep.abstention_rate,
            "report_path": str(path),
        }
        print(json.dumps(out, indent=2))
        return 0

    if args.command == "optimize":
        rep, path = cmd_optimize(case_dir, backend=args.backend)
        if rep is None:
            print(json.dumps({"error": "No replay_cases.json found."}, indent=2))
            return 1
        out = rep if args.as_json else {
            "case_id": rep["case_id"],
            "backend": rep["backend"],
            "baseline_accuracy": rep["baseline"]["accuracy"],
            "best_candidate_id": rep["best_candidate_id"],
            "best_accuracy": rep["best_metrics"]["accuracy"],
            "accuracy_delta": rep["best_metrics"]["accuracy_delta"],
            "pareto_frontier_count": rep["pareto_frontier_count"],
            "report_path": str(path),
        }
        print(json.dumps(out, indent=2))
        return 0

    if args.command == "compile":
        emitted = cmd_compile(
            case_dir,
            emitters=args.emitters,
            out_dir=args.out_dir,
        )
        print(json.dumps({"case_id": case_dir.name, "compiled": emitted}, indent=2))
        return 0

    if args.command == "run-all":
        summary = run_all(
            case_dir,
            adapters=args.adapters,
            emitters=args.emitters,
            apply_best=args.apply_best,
            prune_slop=args.prune_slop,
            out_dir=args.out_dir,
        )
        if args.as_json:
            print(json.dumps(summary, indent=2))
        else:
            _print_summary_table(summary)
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
