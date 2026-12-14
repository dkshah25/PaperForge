import argparse
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from paperforge.cli import init, main
from paperforge.engine import analyze_convergence, resolve_agent_command, resolve_agent_timeout, update_ledger
from paperforge.io import read, write


class Phase3ConvergenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="p3-test",
            type="research", venue="", agent_command=None, max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)

    def tearDown(self):
        self.temp.cleanup()

    def test_waive_minor_allowed_and_major_rejected(self):
        write(self.root / "issues.json", {
            "citation-inquisitor/M1": {"status": "open", "history": [{"severity": "minor", "id": "M1"}]},
            "citation-inquisitor/C1": {"status": "open", "history": [{"severity": "major", "id": "C1"}]},
        })
        self.assertEqual(main(["waive", str(self.root), "citation-inquisitor/M1", "--reason", "acceptable", "--author", "Alice"]), 0)
        self.assertEqual(main(["waive", str(self.root), "citation-inquisitor/C1", "--reason", "try", "--author", "Alice"]), 2)
        waivers = read(self.root / "waivers.json")
        self.assertIn("citation-inquisitor/M1", waivers)
        self.assertNotIn("citation-inquisitor/C1", waivers)

    def test_issue_fingerprinting_drift_disputed_and_oscillation(self):
        r1 = [{"skill": "s", "issues": [{"id": "OLD-1", "severity": "minor", "status": "open", "location": "sec 1", "finding": "typo here", "evidence": "e", "fix": "f"}]}]
        self.assertEqual(update_ledger(self.root, r1, 1), ["s/OLD-1"])
        # Same fingerprint under NEW-1 -> OLD-1 superseded
        r2 = [{"skill": "s", "issues": [{"id": "NEW-1", "severity": "minor", "status": "disputed", "location": "sec 1", "finding": "typo here", "evidence": "e", "fix": "f"}]}]
        self.assertEqual(update_ledger(self.root, r2, 2), ["s/NEW-1"])
        ledger = read(self.root / "issues.json")
        self.assertEqual(ledger["s/OLD-1"]["status"], "superseded")
        # Second disputed round -> deadlock + disputes.md
        update_ledger(self.root, r2, 3)
        disputed, osc = analyze_convergence(self.root, 3)
        self.assertTrue(disputed)
        self.assertFalse(osc)
        self.assertTrue((self.root / "audits/round-03/disputes.md").exists())
        self.assertTrue((self.root / "audits/round-03/summary.md").exists())

        # Resolve then reopen -> oscillation
        r4 = [{"skill": "s", "issues": [{"id": "NEW-1", "severity": "minor", "status": "resolved", "location": "sec 1", "finding": "typo here", "evidence": "e", "fix": "f"}]}]
        update_ledger(self.root, r4, 4)
        r5 = [{"skill": "s", "issues": [{"id": "NEW-1", "severity": "minor", "status": "open", "location": "sec 1", "finding": "typo here", "evidence": "e", "fix": "f"}]}]
        update_ledger(self.root, r5, 5)
        _, osc2 = analyze_convergence(self.root, 5)
        self.assertTrue(osc2)

    def test_per_stage_agents_and_self_grading_warning(self):
        config = read(self.root / "config.json")
        config["agent_commands"] = {"default": ["agent-a"], "audit": {"citation-inquisitor": ["agent-b"]}}
        config["agent_timeouts"] = {"default": 100, "citation-inquisitor": 250}
        self.assertEqual(resolve_agent_command(config, "plan"), ["agent-a"])
        self.assertEqual(resolve_agent_command(config, "audit:citation-inquisitor"), ["agent-b"])
        self.assertEqual(resolve_agent_timeout(config, "audit:citation-inquisitor"), 250)

        # Identical command across all stages -> status warns
        config.pop("agent_commands")
        config["agent_command"] = ["agent-a"]
        write(self.root / "config.json", config)
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["status", str(self.root)]), 0)
        st = json.loads(buf.getvalue())
        self.assertIn("self_grading_warning", st)


if __name__ == "__main__":
    unittest.main()
