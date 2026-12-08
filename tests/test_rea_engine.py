"""Comprehensive tests for the REA + NeurIPS Workflow Reverse-Engineering Engine."""

from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from engine.adapters import (
    ADAPTER_REGISTRY,
    decompile_directory,
    list_adapters,
)
from engine.certificates import verify_graph
from engine.compilers import compile_graph, list_emitters
from engine.falsifier import falsify_graph, prune_killed_slop
from engine.optimizer import DSPyGEPABackend, ParetoTraceOptimizer, compute_pareto_frontier
from engine.replay import evaluate_graph, evaluate_predicate, load_replay_cases, run_replay
from engine.schema import (
    CertificateReport,
    DecisionGraph,
    DecisionNode,
    FalsificationReport,
    FalsificationVerdict,
    Observation,
    ParetoCandidate,
    RulePredicate,
    SourceArtifact,
)
from engine.xref import build_xref

REPO_ROOT = Path(__file__).resolve().parent.parent
FUNNEL_EXAMPLE = REPO_ROOT / "examples" / "synthetic-funnel-binary"
OPS_EXAMPLE = REPO_ROOT / "examples" / "synthetic-ops-binary"
VERTICAL_EXAMPLE = REPO_ROOT / "examples" / "synthetic-vertical-binary"
PAPER_EXAMPLE = REPO_ROOT / "examples" / "synthetic-paper-binary"


class SchemaTests(unittest.TestCase):
    def test_decision_graph_roundtrip_and_validation(self) -> None:
        graph = DecisionGraph.load(FUNNEL_EXAMPLE / "decision_graph.json")
        restored = DecisionGraph.from_dict(graph.to_dict())
        self.assertEqual(graph.case_id, restored.case_id)
        self.assertEqual(len(graph.nodes), len(restored.nodes))
        self.assertEqual(len(graph.artifacts), len(restored.artifacts))

        with self.assertRaises(ValueError):
            Observation(
                id="bad",
                artifact_id="art",
                span="s",
                actor="a",
                cue="c",
                action="x",
                outcome="y",
                polarity="invalid",  # type: ignore[arg-type]
            )

        with self.assertRaises(ValueError):
            RulePredicate(field="x", op="invalid_op", value=1)  # type: ignore[arg-type]


class AdapterTests(unittest.TestCase):
    def test_all_builtin_adapters_registered(self) -> None:
        names = list_adapters()
        self.assertIn("funnel_binary", names)
        self.assertIn("ops_binary", names)
        self.assertIn("course_binary", names)
        self.assertIn("vertical_binary", names)
        self.assertIn("paper_binary", names)
        self.assertEqual(len(ADAPTER_REGISTRY), len(names))

    def test_vertical_binary_adapter_decompilation(self) -> None:
        artifacts, observations = decompile_directory(VERTICAL_EXAMPLE, adapters=["vertical_binary"])
        kinds = {a.kind for a in artifacts}
        self.assertEqual(
            kinds,
            {
                "vertical_review_exhaust",
                "vertical_tender_exhaust",
                "vertical_job_exhaust",
                "vertical_economics_and_regs",
            },
        )
        rev_art = next(a for a in artifacts if a.kind == "vertical_review_exhaust")
        self.assertGreaterEqual(rev_art.extracted_signals["low_star_leaks"], 3)
        self.assertGreaterEqual(rev_art.extracted_signals["high_star_wins"], 2)
        job_art = next(a for a in artifacts if a.kind == "vertical_job_exhaust")
        self.assertIn("Simpro", job_art.extracted_signals["incumbent_stack"])
        self.assertIn("Xero", job_art.extracted_signals["incumbent_stack"])
        self.assertGreaterEqual(len(observations), 12)

    def test_paper_binary_adapter_decompilation(self) -> None:
        artifacts, observations = decompile_directory(PAPER_EXAMPLE, adapters=["paper_binary"])
        kinds = {a.kind for a in artifacts}
        self.assertEqual(kinds, {"paper_specification", "paper_ablation_table"})
        abl_art = next(a for a in artifacts if a.kind == "paper_ablation_table")
        self.assertEqual(len(abl_art.extracted_signals["load_bearing_components"]), 2)
        self.assertEqual(len(abl_art.extracted_signals["cosmetic_theatre_components"]), 2)
        cues = {o.cue for o in observations}
        self.assertIn("ablation_load_bearing", cues)
        self.assertIn("ablation_negligible_theatre", cues)
        self.assertIn("hidden_assumption_fragility", cues)

    def test_funnel_binary_adapter_decompilation(self) -> None:
        artifacts, observations = decompile_directory(FUNNEL_EXAMPLE, adapters=["funnel_binary"])
        kinds = {a.kind for a in artifacts}
        self.assertEqual(kinds, {"meta_ad_library", "landing_page_html", "video_hook_script"})

        ad_art = next(a for a in artifacts if a.kind == "meta_ad_library")
        ranked = ad_art.extracted_signals["ranked_ads"]
        self.assertEqual(ranked[0]["ad_id"], "hv_ad_001")
        self.assertGreater(ranked[0]["active_days"], ranked[-1]["active_days"])
        self.assertIn("0-3s", ranked[0]["video_timestamps"])
        self.assertTrue(ranked[0]["qualifiers"])

        lp_art = next(a for a in artifacts if a.kind == "landing_page_html")
        self.assertLessEqual(lp_art.extracted_signals["nav_link_count"], 2)
        self.assertEqual(lp_art.extracted_signals["escape_hatch_count"], 0)
        self.assertEqual(lp_art.extracted_signals["form_count"], 1)
        self.assertEqual(lp_art.extracted_signals["input_field_count"], 4)
        self.assertEqual(lp_art.extracted_signals["calendar_embed_count"], 1)
        self.assertTrue(lp_art.extracted_signals["has_headline_proof_match"])
        self.assertGreaterEqual(len(observations), 8)

    def test_ops_binary_adapter_decompilation_and_before_after_diff(self) -> None:
        artifacts, observations = decompile_directory(OPS_EXAMPLE, adapters=["ops_binary"])
        kinds = {a.kind for a in artifacts}
        self.assertEqual(
            kinds,
            {"transcript_or_email", "tabular_ledger", "before_snapshot", "after_revision"},
        )
        after_art = next(a for a in artifacts if a.kind == "after_revision")
        diff_fields = {d["field"] for d in after_art.extracted_signals["structural_diffs"]}
        self.assertIn("margin_pct", diff_fields)
        self.assertIn("deposit_pct", diff_fields)

        rev_obs = [o for o in observations if o.polarity == "revision"]
        self.assertGreaterEqual(len(rev_obs), 2)

    def test_course_binary_adapter_md_json_and_vtt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lessons = root / "lessons"
            lessons.mkdir()
            (lessons / "lesson_01.md").write_text(
                "# Lesson 1: Layout Check\n"
                "Always verify that the headline matches the source metric.\n"
                "Never approve a draft with missing citations.\n",
                encoding="utf-8",
            )
            (lessons / "course_package.json").write_text(
                json.dumps(
                    {
                        "title": "Synthetic Editing Course",
                        "lessons": [
                            {
                                "title": "Pacing",
                                "transcript": "When you notice a 4 second pause, stop and trim the clip.",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            (lessons / "lesson_01.vtt").write_text(
                "WEBVTT\n\n"
                "00:00:01.000 --> 00:00:04.000\n"
                "If you see clipped audio, reject if peak exceeds 0dB.\n",
                encoding="utf-8",
            )

            artifacts, observations = decompile_directory(root, adapters=["course_binary"])
            self.assertEqual(len(artifacts), 3)
            self.assertEqual(
                {a.kind for a in artifacts},
                {"course_lesson_markdown", "course_package_json", "course_captions"},
            )
            self.assertGreaterEqual(len(observations), 4)
            self.assertTrue(all(o.actor == "instructor" for o in observations))


class XrefAndCertificateTests(unittest.TestCase):
    def test_xref_detects_actor_contradiction_and_orphans(self) -> None:
        ops_graph = DecisionGraph.load(OPS_EXAMPLE / "decision_graph.json")
        xref = build_xref(ops_graph)
        conflict_cues = {c.cue for c in xref.contradictions}
        self.assertIn("rush_lead_time", conflict_cues)
        rush_conflict = next(c for c in xref.contradictions if c.cue == "rush_lead_time")
        self.assertEqual(rush_conflict.kind, "actor_conflict")
        self.assertIn("Marcus", rush_conflict.actors)
        self.assertIn("Tessa", rush_conflict.actors)
        self.assertIn("node_rush_schedule_gate", rush_conflict.node_ids)

        # Orphan node check
        ops_graph.nodes.append(
            DecisionNode(
                id="node_orphan_test",
                stage="99-orphan",
                title="Orphan Node",
                question="Unbacked?",
                predicates=[RulePredicate(field="x", op="eq", value=1)],
                evidence_ids=[],
                obligation="Must have evidence.",
                counterexample_check="Fails if unsupported.",
            )
        )
        xref2 = build_xref(ops_graph)
        self.assertTrue(
            any(c.kind == "orphan_decision" and "node_orphan_test" in c.node_ids for c in xref2.contradictions)
        )

    def test_certificates_proven_on_clean_funnel(self) -> None:
        graph = DecisionGraph.load(FUNNEL_EXAMPLE / "decision_graph.json")
        report = verify_graph(graph, FUNNEL_EXAMPLE)
        self.assertTrue(report.gate_passed)
        self.assertEqual(report.proven_count, 3)
        self.assertEqual(report.unproven_count, 0)
        self.assertEqual(report.abstain_count, 0)

    def test_certificates_downgrade_contradiction_to_abstain(self) -> None:
        graph = DecisionGraph.load(OPS_EXAMPLE / "decision_graph.json")
        report = verify_graph(graph, OPS_EXAMPLE)
        self.assertTrue(report.gate_passed)
        by_node = report.by_node_id()
        self.assertEqual(by_node["node_margin_floor"].status, "PROVEN")
        self.assertEqual(by_node["node_deposit_terms"].status, "PROVEN")
        self.assertEqual(by_node["node_rush_schedule_gate"].status, "ABSTAIN")

    def test_certificates_detect_sha256_tampering(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            case_copy = Path(tmp) / "funnel"
            shutil.copytree(FUNNEL_EXAMPLE, case_copy)

            # Tamper with landing_page.html after hash was recorded
            lp = case_copy / "sources" / "landing_page.html"
            lp.write_text(lp.read_text(encoding="utf-8") + "\n<!-- tampered -->\n", encoding="utf-8")

            graph = DecisionGraph.load(case_copy / "decision_graph.json")
            report = verify_graph(graph, case_copy)
            self.assertFalse(report.gate_passed)
            self.assertGreater(report.unproven_count, 0)
            by_node = report.by_node_id()
            self.assertEqual(by_node["node_lp_friction_gate"].status, "UNPROVEN")
            self.assertTrue(
                any("SHA-256 mismatch" in r for r in by_node["node_lp_friction_gate"].reasons)
            )


class ReplayAndOptimizerTests(unittest.TestCase):
    def test_all_predicate_operators(self) -> None:
        sample = {"a": 10, "b": "Solar Roof", "tags": ["au", "nsw"], "present": True}
        self.assertTrue(evaluate_predicate(RulePredicate("a", "eq", 10), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("a", "neq", 5), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("a", "gt", 9), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("a", "gte", 10), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("a", "lt", 11), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("a", "lte", 10), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("a", "in", [5, 10, 15]), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("b", "contains", "solar"), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("tags", "contains", "nsw"), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("b", "regex", r"^Solar\s+Roof$"), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("present", "exists", True), sample)["passed"])
        self.assertTrue(evaluate_predicate(RulePredicate("absent", "exists", False), sample)["passed"])

    def test_shadow_replay_abstains_on_missing_and_generates_actionable_trace(self) -> None:
        graph = DecisionGraph.load(FUNNEL_EXAMPLE / "decision_graph.json")
        certs = verify_graph(graph, FUNNEL_EXAMPLE)
        cases = load_replay_cases(FUNNEL_EXAMPLE / "replay_cases.json")
        report = run_replay(graph, cases, certificate_report=certs)

        self.assertEqual(report.total_cases, 8)
        self.assertAlmostEqual(report.accuracy, 0.75)
        self.assertEqual(report.false_positive_rate, 0.0)

        # Missing-field case fn_08 abstained cleanly
        diff_08 = next(d for d in report.diffs if d.case_id == "fn_08")
        self.assertTrue(diff_08.abstained)
        self.assertTrue(diff_08.matched)

        # Mismatch case fn_03 has structured actionable_trace
        diff_03 = next(d for d in report.diffs if d.case_id == "fn_03")
        self.assertFalse(diff_03.matched)
        self.assertIn("failing_predicates", diff_03.actionable_trace)
        self.assertEqual(diff_03.actionable_trace["failing_predicates"][0]["field"], "active_days")

    def test_pareto_optimizer_improves_both_fixtures(self) -> None:
        opt = ParetoTraceOptimizer()
        for case_dir in (FUNNEL_EXAMPLE, OPS_EXAMPLE):
            with self.subTest(case=case_dir.name):
                graph = DecisionGraph.load(case_dir / "decision_graph.json")
                certs = verify_graph(graph, case_dir)
                cases = load_replay_cases(case_dir / "replay_cases.json")
                base = run_replay(graph, cases, certificate_report=certs)
                result = opt.optimize(graph, cases, baseline_report=base, certificate_report=certs)

                self.assertGreater(result["best_metrics"]["accuracy"], base.accuracy)
                self.assertEqual(result["best_metrics"]["accuracy"], 1.0)
                self.assertEqual(result["best_metrics"]["false_positive_rate"], 0.0)
                self.assertGreaterEqual(result["pareto_frontier_count"], 1)
                self.assertTrue(all(c["is_pareto_optimal"] for c in result["pareto_frontier"]))

    def test_pareto_dominance_math(self) -> None:
        c1 = ParetoCandidate("c1", [], accuracy=0.9, abstention_rate=0.1, false_positive_rate=0.0, complexity=3)
        c2 = ParetoCandidate("c2", [], accuracy=0.8, abstention_rate=0.1, false_positive_rate=0.05, complexity=4)
        c3 = ParetoCandidate("c3", [], accuracy=0.85, abstention_rate=0.1, false_positive_rate=0.0, complexity=2)
        ranked = compute_pareto_frontier([c1, c2, c3])
        frontier_ids = {c.candidate_id for c in ranked if c.is_pareto_optimal}
        self.assertEqual(frontier_ids, {"c1", "c3"})

    def test_dspy_gepa_backend_hook_cleanly_reports_availability(self) -> None:
        backend = DSPyGEPABackend()
        info = backend.availability_report()
        self.assertEqual(info["backend"], "dspy_gepa")
        self.assertIn("dspy_installed", info)
        self.assertIn("api_key_present", info)
        if not backend.is_available():
            graph = DecisionGraph.load(FUNNEL_EXAMPLE / "decision_graph.json")
            cases = load_replay_cases(FUNNEL_EXAMPLE / "replay_cases.json")
            with self.assertRaises(RuntimeError):
                backend.optimize(graph, cases)


class CompilerAndCLISubprocessTests(unittest.TestCase):
    def test_compilers_emit_and_generated_evaluator_and_regression_suite_pass_in_subprocess(self) -> None:
        self.assertEqual(set(list_emitters()), {"canvas", "evaluator", "skill"})

        with tempfile.TemporaryDirectory() as tmp:
            case_copy = Path(tmp) / "ops_case"
            shutil.copytree(OPS_EXAMPLE, case_copy)

            # Run full CLI pipeline with --apply-best --json
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "engine",
                    "run-all",
                    str(case_copy),
                    "--apply-best",
                    "--json",
                ],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"CLI failed:\n{proc.stderr}\n{proc.stdout}")
            summary = json.loads(proc.stdout)
            self.assertTrue(summary["certificates"]["gate_passed"])
            self.assertEqual(summary["optimize"]["best_accuracy"], 1.0)

            compiled_dir = case_copy / "compiled"
            eval_py = compiled_dir / "evaluator.py"
            reg_py = compiled_dir / "test_replay_regression.py"
            skill_md = compiled_dir / "skill" / "SKILL.md"
            contract_json = compiled_dir / "skill" / "decision_contract.json"
            canvas_html = compiled_dir / "rea-canvas.html"

            for path in (eval_py, reg_py, skill_md, contract_json, canvas_html):
                self.assertTrue(path.exists(), f"Missing compiled artifact: {path}")

            # 1. Execute generated standalone evaluator.py in an isolated subprocess
            eval_proc = subprocess.run(
                [
                    sys.executable,
                    str(eval_py),
                    json.dumps(
                        {
                            "margin_pct": 25.5,
                            "deposit_pct": 30,
                            "lead_time_days": 10,
                            "rush_surcharge_pct": 0,
                        }
                    ),
                ],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(eval_proc.returncode, 0, eval_proc.stderr)
            eval_out = json.loads(eval_proc.stdout)
            self.assertEqual(eval_out["decision"], "APPROVE")
            self.assertFalse(eval_out["abstained"])

            # 2. Verify rush order triggers certificate ABSTAIN -> ESCALATE_OWNER in standalone evaluator
            rush_proc = subprocess.run(
                [
                    sys.executable,
                    str(eval_py),
                    json.dumps(
                        {
                            "margin_pct": 29.5,
                            "deposit_pct": 35,
                            "lead_time_days": 4,
                            "rush_surcharge_pct": 0,
                        }
                    ),
                ],
                cwd=tmp,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(rush_proc.returncode, 0, rush_proc.stderr)
            rush_out = json.loads(rush_proc.stdout)
            self.assertEqual(rush_out["decision"], "ESCALATE_OWNER")
            self.assertTrue(rush_out["abstained"])
            self.assertTrue(rush_out["owner_escalation_required"])

            # 3. Execute generated locked regression suite in subprocess
            reg_proc = subprocess.run(
                [sys.executable, "-m", "unittest", str(reg_py)],
                cwd=str(compiled_dir),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(
                reg_proc.returncode,
                0,
                f"Generated regression tests failed:\n{reg_proc.stderr}\n{reg_proc.stdout}",
            )

            # 4. Verify SKILL.md frontmatter & HTML canvas telemetry
            skill_text = skill_md.read_text(encoding="utf-8")
            self.assertTrue(skill_text.startswith("---\nname: redgum-steelworks-quoting\n"))
            self.assertIn("Stage-by-Stage Decision Table", skill_text)

            html_text = canvas_html.read_text(encoding="utf-8")
            self.assertIn("REA Workflow Canvas", html_text)
            self.assertIn("node_rush_schedule_gate", html_text)
            self.assertIn("actor_conflict", html_text)

    def test_individual_cli_subcommands_end_to_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            case_copy = Path(tmp) / "funnel_case"
            shutil.copytree(FUNNEL_EXAMPLE, case_copy)
            for cmd in ("ingest", "xref", "verify", "falsify", "replay", "optimize", "compile"):
                with self.subTest(subcommand=cmd):
                    proc = subprocess.run(
                        [sys.executable, "-m", "engine", cmd, str(case_copy)],
                        cwd=str(REPO_ROOT),
                        capture_output=True,
                        text=True,
                        check=False,
                    )
                    self.assertEqual(
                        proc.returncode,
                        0,
                        f"Subcommand {cmd} failed:\n{proc.stderr}\n{proc.stdout}",
                    )
                    parsed = json.loads(proc.stdout)
                    self.assertIsInstance(parsed, dict)

    def test_vertical_and_paper_fixtures_end_to_end_with_prune_slop(self) -> None:
        for name, fixture_dir in (
            ("vertical", VERTICAL_EXAMPLE),
            ("paper", PAPER_EXAMPLE),
        ):
            with self.subTest(fixture=name), tempfile.TemporaryDirectory() as tmp:
                case_copy = Path(tmp) / f"{name}_case"
                shutil.copytree(fixture_dir, case_copy)
                # Standalone `falsify` should exit non-zero because intentional slop node exists
                fals_proc = subprocess.run(
                    [sys.executable, "-m", "engine", "falsify", str(case_copy)],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(fals_proc.returncode, 1)
                fals_summary = json.loads(fals_proc.stdout)
                self.assertEqual(fals_summary["killed_slop"], 1)

                # `run-all --prune-slop --apply-best` should prune killed slop, hit 100%, and pass generated tests
                proc = subprocess.run(
                    [
                        sys.executable,
                        "-m",
                        "engine",
                        "run-all",
                        str(case_copy),
                        "--prune-slop",
                        "--apply-best",
                        "--json",
                    ],
                    cwd=str(REPO_ROOT),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(proc.returncode, 0, f"{proc.stderr}\n{proc.stdout}")
                summary = json.loads(proc.stdout)
                self.assertTrue(summary["certificates"]["gate_passed"])
                self.assertEqual(summary["falsifier"]["killed_slop"], 1)
                self.assertTrue(summary["falsifier"]["pruned_for_compile"])
                self.assertEqual(summary["optimize"]["best_accuracy"], 1.0)

                compiled_dir = case_copy / "compiled"
                canvas_html = (compiled_dir / "rea-canvas.html").read_text(encoding="utf-8")
                skill_md = (compiled_dir / "skill" / "SKILL.md").read_text(encoding="utf-8")
                self.assertIn("Reviewer-2 Slop-Kill Ledger", canvas_html)
                self.assertIn("KILLED_SLOP", canvas_html)
                self.assertIn("Reviewer-2 Slop-Kill Ledger", skill_md)

                reg_proc = subprocess.run(
                    [sys.executable, "-m", "unittest", "test_replay_regression"],
                    cwd=str(compiled_dir),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                self.assertEqual(reg_proc.returncode, 0, f"{reg_proc.stderr}\n{reg_proc.stdout}")


class FalsifierTests(unittest.TestCase):
    def test_falsifier_kills_brochure_slop_and_cosmetic_math_theatre(self) -> None:
        v_graph = DecisionGraph.load(VERTICAL_EXAMPLE / "decision_graph.json")
        v_rep = falsify_graph(v_graph)
        self.assertEqual(v_rep.survived_count, 3)
        self.assertEqual(v_rep.killed_slop_count, 1)
        self.assertFalse(v_rep.gate_passed)
        by_id = v_rep.by_node_id()
        self.assertEqual(by_id["node_v04_slop_brand_synergy"].status, "KILLED_SLOP")
        self.assertIn("brochure_value_prop", by_id["node_v04_slop_brand_synergy"].slop_flags)

        p_graph = DecisionGraph.load(PAPER_EXAMPLE / "decision_graph.json")
        p_rep = falsify_graph(p_graph)
        self.assertEqual(p_rep.survived_count, 2)
        self.assertEqual(p_rep.killed_slop_count, 1)
        p_by_id = p_rep.by_node_id()
        self.assertEqual(p_by_id["node_p03_theatre_belief_smoother"].status, "KILLED_SLOP")
        self.assertIn("ablation_negligible_theatre", p_by_id["node_p03_theatre_belief_smoother"].slop_flags)

    def test_falsifier_downgrades_zero_contrast_brochure_to_abstain(self) -> None:
        graph = DecisionGraph(
            case_id="single-polarity-test",
            domain="test",
            nodes=[
                DecisionNode(
                    id="node_only_wins",
                    stage="01",
                    title="Landing Page CTA Count",
                    question="Does the page keep competing CTAs <= 2?",
                    predicates=[RulePredicate(field="competing_ctas", op="lte", value=2)],
                    evidence_ids=["obs_w1"],
                    obligation="Limit competing CTAs to <= 2 on conversion pages.",
                    counterexample_check="Reject pages displaying 3 or more competing call-to-action buttons.",
                )
            ],
            artifacts=[
                SourceArtifact(
                    id="art_1",
                    adapter="funnel_binary",
                    path="sources/one_page.html",
                    sha256="abc",
                    kind="landing_page_html",
                )
            ],
            observations=[
                Observation(
                    id="obs_w1",
                    artifact_id="art_1",
                    span="dom:hero",
                    actor="architect",
                    cue="single_cta",
                    action="ctas=1",
                    outcome="clean",
                    polarity="win",
                )
            ],
        )
        rep = falsify_graph(graph)
        self.assertEqual(rep.abstain_count, 1)
        self.assertEqual(rep.survived_count, 0)
        self.assertEqual(rep.verdicts[0].status, "ABSTAIN_NO_CONTRAST")

    def test_prune_killed_slop_stitches_routing_and_enforce_blocks_slop(self) -> None:
        v_graph = DecisionGraph.load(VERTICAL_EXAMPLE / "decision_graph.json")
        v_rep = falsify_graph(v_graph)

        # Unpruned evaluation with enforce_falsification=True must abstain at the killed node
        raw_res = evaluate_graph(
            v_graph,
            {
                "complaint_leak_rate_pct": 34,
                "manual_admin_ftes": 2,
                "recurring_contract_value_aud": 320000,
                "gross_margin_pct": 27,
                "has_mandatory_compliance_logs": True,
                "has_good_vibes": True,
            },
            falsification_report=v_rep,
            enforce_falsification=True,
        )
        self.assertEqual(raw_res["decision"], "ESCALATE_OWNER")
        self.assertTrue(raw_res["abstained"])

        # Pruned graph excises killed slop and stitches node_v03 -> APPROVE
        pruned = prune_killed_slop(v_graph, v_rep)
        self.assertEqual(len(pruned.nodes), 3)
        self.assertEqual(pruned.get_node("node_v03_statutory_compliance_moat").on_pass, "APPROVE")
        clean_res = evaluate_graph(
            pruned,
            {
                "complaint_leak_rate_pct": 34,
                "manual_admin_ftes": 2,
                "recurring_contract_value_aud": 320000,
                "gross_margin_pct": 27,
                "has_mandatory_compliance_logs": True,
            },
        )
        self.assertEqual(clean_res["decision"], "APPROVE")

    def test_gate5_blocks_cross_domain_causal_leap_and_abstains_in_replay(self) -> None:
        """Rule 5A: Outreach pitch claim citing only vertical tender/review wins + 0/10 loss -> ABSTAIN_CAUSAL_LEAP."""
        graph = DecisionGraph(
            case_id="synthetic-causal-leap-outreach",
            domain="vertical_decompilation",
            nodes=[
                DecisionNode(
                    id="node_outreach_pitch_leap",
                    stage="03-wedge-discipline",
                    title="Statutory Workflow Outreach Anchor (No Generic Starter Kit)",
                    question="Does cold outreach anchor on statutory claim clocks instead of generic AI starter kits?",
                    cues=["statutory_outreach_wedge"],
                    predicates=[
                        RulePredicate(field="uses_generic_ai_kit_pitch", op="eq", value=False),
                        RulePredicate(field="anchored_to_statutory_workflow", op="eq", value=True),
                    ],
                    on_pass="APPROVE",
                    on_fail="REJECT",
                    on_abstain="ESCALATE_OWNER",
                    evidence_ids=["obs_tnd_w1", "obs_rev_w1", "obs_out_l1"],
                    obligation=(
                        "Block generic Day-1 starter kit pitches that got 0/10 replies in cold outreach; "
                        "require outreach to anchor on statutory compliance deadlines."
                    ),
                    counterexample_check=(
                        "Reject any cold outreach email leading with a generic AI starter kit pitch (0/10 replies)."
                    ),
                    confounder_check="Separates offer framing from sender domain deliverability.",
                )
            ],
            artifacts=[
                SourceArtifact(
                    id="art_tenders",
                    adapter="vertical_binary",
                    path="sources/tenders_exhaust.csv",
                    sha256="aaa111",
                    kind="vertical_tender_exhaust",
                    excerpt="Tenders (5): median=$450,000",
                ),
                SourceArtifact(
                    id="art_reviews",
                    adapter="vertical_binary",
                    path="sources/reviews_exhaust.json",
                    sha256="bbb222",
                    kind="vertical_review_exhaust",
                    excerpt="Reviews (6): 4 bleed leaks vs 2 wins",
                ),
                SourceArtifact(
                    id="art_outreach_loss",
                    adapter="ops_binary",
                    path="sources/outreach_log.csv",
                    sha256="ccc333",
                    kind="tabular_ledger",
                    metadata={"columns": ["send_id", "pitch_variant", "reply_status"]},
                    excerpt="Outreach send log: 10 generic cold emails, 0 positive replies",
                ),
            ],
            observations=[
                Observation(
                    id="obs_tnd_w1",
                    artifact_id="art_tenders",
                    span="tender:1 (Public Infrastructure Agency)",
                    actor="procurement_market",
                    cue="high_value_tender_seam",
                    action="category=civil_works; value_aud=450000; margin_pct=24.0; status=awarded",
                    outcome="defensible_award",
                    polarity="win",
                ),
                Observation(
                    id="obs_rev_w1",
                    artifact_id="art_reviews",
                    span="review:1 (5.0*, Synthetic Builder Co)",
                    actor="end_customer",
                    cue="fast_reliable_execution",
                    action="Clean monthly supplier statements and accurate progress claims.",
                    outcome="retained_customer (5.0 stars)",
                    polarity="win",
                ),
                Observation(
                    id="obs_out_l1",
                    artifact_id="art_outreach_loss",
                    span="row:1 (send_001)",
                    actor="outbound_rep",
                    cue="generic_kit_cold_send",
                    action="pitch_variant=generic_starter_kit; replies=0/10",
                    outcome="NO_REPLY",
                    polarity="loss",
                ),
            ],
        )

        rep = falsify_graph(graph)
        self.assertEqual(rep.causal_leap_count, 1)
        self.assertEqual(rep.survived_count, 0)
        self.assertEqual(rep.killed_slop_count, 0)
        self.assertFalse(rep.gate_passed)

        verdict = rep.by_node_id()["node_outreach_pitch_leap"]
        self.assertEqual(verdict.status, "ABSTAIN_CAUSAL_LEAP")
        self.assertEqual(verdict.causal_bridge_status, "CAUSAL_LEAP")
        self.assertEqual(verdict.claimed_domain, "outreach_conversion")
        self.assertEqual(verdict.observed_win_domains, ["vertical_economics"])
        self.assertIn("cross_domain_causal_leap", verdict.slop_flags)
        self.assertTrue(
            any("outreach_conversion" in r and "vertical_economics" in r for r in verdict.reasons)
        )

        # Replay with enforce_falsification=True MUST abstain / ESCALATE_OWNER
        eval_res = evaluate_graph(
            graph,
            {"uses_generic_ai_kit_pitch": False, "anchored_to_statutory_workflow": True},
            falsification_report=rep,
            enforce_falsification=True,
        )
        self.assertEqual(eval_res["decision"], "ESCALATE_OWNER")
        self.assertTrue(eval_res["abstained"])
        self.assertIn("ABSTAIN_CAUSAL_LEAP", eval_res["node_traces"][0]["reason"])

    def test_gate5_blocks_unobserved_speculative_after_md_hypothesis(self) -> None:
        """Rule 5B: Speculative before.md/after.md (`tacit_text_revision` + 'reframes'/'expected to') -> UNOBSERVED_HYPOTHESIS."""
        graph = DecisionGraph(
            case_id="synthetic-speculative-after-md",
            domain="vertical_decompilation",
            nodes=[
                DecisionNode(
                    id="node_speculative_pitch_rewrite",
                    stage="02-outreach-rewrite",
                    title="Rewritten Statutory Cold Email Hook",
                    question="Does the rewritten cold email hook replace generic starter kits with statutory audit clocks?",
                    cues=["tacit_text_revision"],
                    predicates=[
                        RulePredicate(field="uses_statutory_hook", op="eq", value=True),
                    ],
                    on_pass="APPROVE",
                    on_fail="REJECT",
                    on_abstain="ESCALATE_OWNER",
                    evidence_ids=["obs_diff_after_001", "obs_diff_after_002"],
                    obligation=(
                        "Use the rewritten statutory compliance cold email hook instead of generic starter kit outreach."
                    ),
                    counterexample_check=(
                        "Reject generic cold email templates that recorded 0/10 replies in prior outreach tests."
                    ),
                    confounder_check="Controls for identical prospect list and M365 stack.",
                )
            ],
            artifacts=[
                SourceArtifact(
                    id="art_before_md",
                    adapter="ops_binary",
                    path="sources/before.md",
                    sha256="ddd444",
                    kind="before_snapshot",
                    metadata={"paired_with": "after.md"},
                    excerpt="# Before: Generic Cold Outreach (0/10 replies)",
                    extracted_signals={"diff_count": 2, "is_structured_diff": False},
                ),
                SourceArtifact(
                    id="art_after_md",
                    adapter="ops_binary",
                    path="sources/after.md",
                    sha256="eee555",
                    kind="after_revision",
                    metadata={"paired_with": "before.md"},
                    excerpt="# After: Proposed Statutory Wedge — Reframes outreach and is expected to convert.",
                    extracted_signals={
                        "is_structured_diff": False,
                        "structural_diffs": [
                            {"diff_line": "-# Before: Generic Cold Outreach (0/10 replies)"},
                            {
                                "diff_line": "+- Outcome: Reframes our offer as statutory margin insurance; proposed pitch should convert."
                            },
                        ],
                    },
                ),
            ],
            observations=[
                Observation(
                    id="obs_diff_after_001",
                    artifact_id="art_after_md",
                    span="diff:before.md->after.md#1",
                    actor="human_reviewer",
                    cue="tacit_text_revision",
                    action="-# Before: Generic Cold Outreach (0/10 replies)",
                    outcome="human_correction",
                    polarity="revision",
                ),
                Observation(
                    id="obs_diff_after_002",
                    artifact_id="art_after_md",
                    span="diff:before.md->after.md#2",
                    actor="human_reviewer",
                    cue="tacit_text_revision",
                    action="+- Outcome: Reframes our offer as statutory margin insurance; proposed pitch should convert.",
                    outcome="human_correction",
                    polarity="revision",
                ),
            ],
        )

        rep = falsify_graph(graph)
        self.assertEqual(rep.causal_leap_count, 1)
        self.assertEqual(rep.survived_count, 0)
        self.assertFalse(rep.gate_passed)

        verdict = rep.by_node_id()["node_speculative_pitch_rewrite"]
        self.assertEqual(verdict.status, "ABSTAIN_CAUSAL_LEAP")
        self.assertEqual(verdict.causal_bridge_status, "UNOBSERVED_HYPOTHESIS")
        self.assertEqual(verdict.claimed_domain, "outreach_conversion")
        self.assertEqual(verdict.observed_win_domains, [])
        self.assertIn("unobserved_speculative_hypothesis", verdict.slop_flags)
        self.assertIn("unverified_text_revision_diff", verdict.slop_flags)
        self.assertIn("speculative_reframes", verdict.slop_flags)

        eval_res = evaluate_graph(
            graph,
            {"uses_statutory_hook": True},
            falsification_report=rep,
            enforce_falsification=True,
        )
        self.assertEqual(eval_res["decision"], "ESCALATE_OWNER")
        self.assertTrue(eval_res["abstained"])

    def test_gate5_allows_legitimate_same_channel_observed_outreach_win(self) -> None:
        """Observed same-channel outreach win + loss in outreach ledger MUST survive Gate 5."""
        graph = DecisionGraph(
            case_id="synthetic-verified-outreach",
            domain="outreach_conversion",
            nodes=[
                DecisionNode(
                    id="node_verified_outreach_wedge",
                    stage="01-outreach",
                    title="Verified Statutory Outreach Anchor",
                    question="Does the cold email pitch anchor on a live statutory compliance clock instead of a generic kit?",
                    cues=["outreach_statutory_reply"],
                    predicates=[
                        RulePredicate(field="uses_generic_ai_kit_pitch", op="eq", value=False),
                        RulePredicate(field="anchored_to_statutory_workflow", op="eq", value=True),
                    ],
                    on_pass="APPROVE",
                    on_fail="REJECT",
                    on_abstain="ESCALATE_OWNER",
                    evidence_ids=["obs_out_w1", "obs_out_l1"],
                    obligation=(
                        "Require cold outreach emails to anchor on statutory deadlines (3/10 positive replies and 2 booked calls vs 0/10 for generic kits)."
                    ),
                    counterexample_check=(
                        "Reject generic AI starter-kit cold emails that recorded 0/10 replies in the same outreach cohort."
                    ),
                    confounder_check="Controlled on identical sender domain and 25-250 staff target cohort.",
                )
            ],
            artifacts=[
                SourceArtifact(
                    id="art_outreach_ledger",
                    adapter="ops_binary",
                    path="sources/outreach_campaign_ledger.csv",
                    sha256="fff666",
                    kind="tabular_ledger",
                    metadata={"columns": ["send_id", "pitch_variant", "reply_status", "outcome"]},
                    excerpt="Outreach campaign ledger: 20 sends, 3 positive replies / booked calls on statutory wedge vs 0/10 on generic kit.",
                )
            ],
            observations=[
                Observation(
                    id="obs_out_w1",
                    artifact_id="art_outreach_ledger",
                    span="row:1 (send_101)",
                    actor="prospect_md",
                    cue="outreach_positive_reply",
                    action="pitch_variant=statutory_clock_wedge; reply_status=positive_reply",
                    outcome="BOOKED_CALL",
                    polarity="win",
                ),
                Observation(
                    id="obs_out_l1",
                    artifact_id="art_outreach_ledger",
                    span="row:2 (send_002)",
                    actor="prospect_md",
                    cue="outreach_generic_no_reply",
                    action="pitch_variant=generic_starter_kit; reply_status=no_reply",
                    outcome="NO_REPLY",
                    polarity="loss",
                ),
            ],
        )

        rep = falsify_graph(graph)
        self.assertEqual(rep.survived_count, 1)
        self.assertEqual(rep.causal_leap_count, 0)
        self.assertEqual(rep.killed_slop_count, 0)
        self.assertTrue(rep.gate_passed)

        verdict = rep.by_node_id()["node_verified_outreach_wedge"]
        self.assertEqual(verdict.status, "SURVIVED")
        self.assertEqual(verdict.causal_bridge_status, "VERIFIED")
        self.assertEqual(verdict.claimed_domain, "outreach_conversion")
        self.assertEqual(verdict.observed_win_domains, ["outreach_conversion"])

        eval_res = evaluate_graph(
            graph,
            {"uses_generic_ai_kit_pitch": False, "anchored_to_statutory_workflow": True},
            falsification_report=rep,
            enforce_falsification=True,
        )
        self.assertEqual(eval_res["decision"], "APPROVE")
        self.assertFalse(eval_res["abstained"])

    def test_gate5_surfaces_causal_leap_across_schema_cli_canvas_skill_and_evaluator(self) -> None:
        """Schema roundtrip, CLI --no-write, Canvas, Skill, and compiled evaluator all expose ABSTAIN_CAUSAL_LEAP."""
        # Schema validation & backwards-compatible roundtrip
        node = DecisionNode(
            id="n1",
            stage="01",
            title="Test Node",
            question="Q?",
            mechanism_domain="outreach_conversion",
        )
        self.assertEqual(DecisionNode.from_dict(node.to_dict()).mechanism_domain, "outreach_conversion")
        self.assertEqual(
            DecisionNode.from_dict({"id": "legacy", "title": "Legacy"}).mechanism_domain, ""
        )

        with self.assertRaises(ValueError):
            FalsificationVerdict(
                node_id="bad",
                title="Bad",
                status="ABSTAIN_CAUSAL_LEAP",
                causal_bridge_status="INVALID_BRIDGE",  # type: ignore[arg-type]
            )

        with tempfile.TemporaryDirectory() as tmp:
            case_dir = Path(tmp) / "leap_case"
            sources = case_dir / "sources"
            sources.mkdir(parents=True)
            tender_file = sources / "tenders_sample.csv"
            tender_file.write_text(
                "buyer,category,value_aud,margin_pct,status\n"
                "Public Agency,civil,500000,25,awarded\n"
                "Commodity Bid,fitout,90000,11,lost\n",
                encoding="utf-8",
            )
            artifacts, observations = decompile_directory(case_dir, adapters=["vertical_binary"])
            win_obs = next(o for o in observations if o.polarity == "win")
            loss_obs = next(o for o in observations if o.polarity == "loss")

            graph = DecisionGraph(
                case_id="leap-surface-check",
                domain="vertical_decompilation",
                adapters_used=["vertical_binary"],
                nodes=[
                    DecisionNode(
                        id="node_leap_pitch",
                        stage="01-pitch",
                        title="Cold Email Pitch Gate",
                        question="Does outreach avoid generic AI starter kit pitches?",
                        cues=["outreach_pitch"],
                        predicates=[RulePredicate(field="uses_generic_pitch", op="eq", value=False)],
                        on_pass="APPROVE",
                        on_fail="REJECT",
                        on_abstain="ESCALATE_OWNER",
                        evidence_ids=[win_obs.id, loss_obs.id],
                        obligation="Block generic starter kit pitches in cold email outreach that received 0/10 replies.",
                        counterexample_check="Reject any cold email campaign using generic starter kits with 0/10 replies.",
                        confounder_check="Separates pitch copy from domain warmup.",
                    )
                ],
                artifacts=artifacts,
                observations=observations,
            )
            graph.save(case_dir / "decision_graph.json")

            # CLI `falsify --no-write` must detect causal leap, exit 1, and NOT create out/
            proc = subprocess.run(
                [sys.executable, "-m", "engine", "falsify", str(case_dir), "--no-write"],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 1)
            cli_out = json.loads(proc.stdout)
            self.assertEqual(cli_out["abstain_causal_leap"], 1)
            self.assertIsNone(cli_out["report_path"])
            self.assertFalse((case_dir / "out" / "falsification_report.json").exists())

            # Compile and verify Canvas, Skill, and Evaluator surfaces
            xref = build_xref(graph)
            certs = verify_graph(graph, case_dir, xref_report=xref)
            fals = falsify_graph(graph)
            rep_roundtrip = FalsificationReport.from_dict(fals.to_dict())
            self.assertEqual(rep_roundtrip.causal_leap_count, 1)

            compiled_dir = case_dir / "compiled"
            compile_graph(
                graph,
                certs,
                None,
                xref,
                compiled_dir,
                falsification_report=fals,
            )

            canvas_html = (compiled_dir / "rea-canvas.html").read_text(encoding="utf-8")
            self.assertIn("ABSTAIN_CAUSAL_LEAP", canvas_html)
            self.assertIn("CAUSAL_LEAP", canvas_html)
            self.assertIn("causal-leap", canvas_html)

            skill_md = (compiled_dir / "skill" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("ABSTAIN_CAUSAL_LEAP", skill_md)
            self.assertIn("causal_bridge", skill_md)
            self.assertIn("Owner-Approval & Abstention Gates", skill_md)

            eval_py = compiled_dir / "evaluator.py"
            eval_check = subprocess.run(
                [
                    sys.executable,
                    "-c",
                    (
                        "import json, sys; sys.path.insert(0, sys.argv[1]); "
                        "import evaluator; "
                        "print(json.dumps(evaluator.evaluate({'uses_generic_pitch': False}, enforce_falsification=True)))"
                    ),
                    str(compiled_dir),
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(eval_check.returncode, 0, eval_check.stderr)
            eval_out = json.loads(eval_check.stdout)
            self.assertEqual(eval_out["decision"], "ESCALATE_OWNER")
            self.assertTrue(eval_out["abstained"])

    def test_root_skill_frontmatter_declares_blackbox_decompiler(self) -> None:
        skill_path = REPO_ROOT / "SKILL.md"
        text = skill_path.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\n"))
        frontmatter = text.split("---", 2)[1]
        self.assertIn("name: blackbox-decompiler", frontmatter)
        for token in ("competitor", "vertical", "NeurIPS", "course"):
            self.assertIn(token, frontmatter)


if __name__ == "__main__":
    unittest.main()
