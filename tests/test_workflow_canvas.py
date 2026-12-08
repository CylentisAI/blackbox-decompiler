"""Regression checks for production verification and historical maps."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from scripts.workflow_canvas import render


class ProductionVerificationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.catalogue = self.root / "run-map.json"
        self.handoff = self.root / "cut.mp4"
        self.handoff.write_bytes(b"test fixture for a selected export")
        self.evidence = self.root / "playback.md"
        self.evidence.write_text("Fixture review of full playback and export.")
        self.stage = {
            "key": "review", "title": "Review the cut", "deliver": "Verified cut",
            "nodes": {name: {"edges": []} for name in ("in", "R01", "R02", "end")},
            "records": {
                "R01": {"title": "Movement plays through", "check": "Play the full lift.",
                        "onFail": "Regenerate the failed action."},
                "R02": {"title": "Export plays", "check": "Decode picture and audio.",
                        "onFail": "Repair the export."},
            },
        }
        proof = {
            "result": "pass", "observation": "Observed the specified result in the fixture.",
            "href": self.evidence.name, "sha256": self.digest(self.evidence),
        }
        self.data = {
            "key": "test", "title": "Test run", "status": "In review", "stages": ["stage.md"],
            "review": {"mode": "auto", "approved": ["review"],
                       "answers": {"R01": "Played the action.", "R02": "Decoded the export."}},
            "outputs": {"review": {"href": self.handoff.name, "sha256": self.digest(self.handoff)}},
            "verification": {"evidence": {"R01": proof.copy(), "R02": proof.copy()}},
        }

    @staticmethod
    def digest(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def render(self, **options):
        (self.root / "stage.md").write_text(
            "```workflow-stage\n" + json.dumps(self.stage) + "\n```\n"
        )
        self.catalogue.write_text(json.dumps(self.data))
        return render(self.catalogue, **options).read_text()

    def test_valid_run_and_proof_render(self):
        html = self.render(verify_run=True)
        self.assertIn('"verificationEvidence": {"R01"', html)
        self.assertIn("Regenerate the failed action.", html)

    def test_one_summary_row_cannot_replace_independent_checks(self):
        del self.stage["records"]["R02"]
        del self.stage["nodes"]["R02"]
        del self.data["review"]["answers"]["R02"]
        del self.data["verification"]["evidence"]["R02"]
        with self.assertRaisesRegex(ValueError, "independent requisites"):
            self.render(verify_run=True)

    def test_atomic_stage_can_record_why_it_has_one_check(self):
        del self.stage["records"]["R02"]
        del self.stage["nodes"]["R02"]
        del self.data["review"]["answers"]["R02"]
        del self.data["verification"]["evidence"]["R02"]
        self.stage["singleRequisiteReason"] = "This stage checks one pre-selected file's readability."
        self.render(verify_run=True)

    def test_valid_export_cannot_stand_in_for_proven_motion(self):
        del self.data["verification"]["evidence"]["R01"]
        with self.assertRaisesRegex(ValueError, "R01: approved stage contains"):
            self.render(verify_run=True)

    def test_live_tick_and_output_require_verified_work(self):
        del self.data["verification"]["evidence"]["R01"]
        self.data["review"]["approved"] = []
        self.data["progress_file"] = "progress.json"
        (self.root / "progress.json").write_text(json.dumps({
            "nodes": {"R01": {"state": "done", "note": "Exported."}},
        }))
        with self.assertRaisesRegex(ValueError, "completion tick"):
            self.render()
        (self.root / "progress.json").write_text(json.dumps({"nodes": {}}))
        with self.assertRaisesRegex(ValueError, "handoff as delivered"):
            self.render()
        del self.data["outputs"]
        self.render()
        with self.assertRaisesRegex(ValueError, "every stage"):
            self.render(verify_run=True)

    def test_changed_evidence_and_output_require_reverification(self):
        self.evidence.write_text("New review file revision.")
        with self.assertRaisesRegex(ValueError, "R01: SHA-256"):
            self.render(verify_run=True)
        for entry in self.data["verification"]["evidence"].values():
            entry["sha256"] = self.digest(self.evidence)
        self.handoff.write_bytes(b"later edit")
        with self.assertRaisesRegex(ValueError, "review: SHA-256"):
            self.render(verify_run=True)

    def test_inapplicable_only_for_documented_condition(self):
        self.data["verification"]["evidence"]["R01"]["result"] = "inapplicable"
        with self.assertRaisesRegex(ValueError, "contract does not permit"):
            self.render(verify_run=True)
        self.stage["records"]["R01"]["inapplicableWhen"] = "Brief specifies an audio-only output."
        self.render(verify_run=True)

    def test_historical_view_cannot_pass_production_verification(self):
        del self.data["verification"]
        with self.assertRaisesRegex(ValueError, "Run catalogues require"):
            self.render()
        self.assertIn("Historical record", self.render(legacy_review=True))
        with self.assertRaisesRegex(ValueError, "cannot bypass"):
            self.render(legacy_review=True, verify_run=True)


if __name__ == "__main__":
    unittest.main()
