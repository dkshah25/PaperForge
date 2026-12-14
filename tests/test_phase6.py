import argparse
import json
import os
import random
import string
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
import pymupdf

from paperforge.cli import init
from paperforge.engine import parse_build_logs, run_agent, snapshot
from paperforge.io import Blocked, inside, read, write
from paperforge.literature import arxiv, merge, openalex
from paperforge.verify import verify_all


class Phase6AdversarialAndFuzzTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="p6-test",
            type="research", venue="", agent_command=None, agent_command_file=None,
            max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)

    def tearDown(self):
        self.temp.cleanup()

    def _run_adv(self, mode, stage="plan", round_no=0, timeout=10):
        cfg = read(self.root / "config.json")
        cfg["agent_command"] = [sys.executable, str(Path(__file__).with_name("adversarial_agent.py"))]
        cfg["agent_timeout_seconds"] = timeout
        write(self.root / "config.json", cfg)
        with patch.dict(os.environ, {"ADVERSARIAL_MODE": mode}):
            run_agent(self.root, cfg, stage, round_no=round_no)

    def test_adversarial_agent_modes_all_block(self):
        with self.assertRaisesRegex(Blocked, "timed out"):
            self._run_adv("timeout", timeout=1)
        (self.root / "pending.json").unlink(missing_ok=True)
        with self.assertRaisesRegex(Blocked, "Agent exited 1"):
            self._run_adv("exit_nonzero_after_receipt")
        (self.root / "pending.json").unlink(missing_ok=True)
        (self.root / "receipts/plan_00.json").unlink(missing_ok=True)
        with self.assertRaisesRegex(Blocked, "Malformed JSON"):
            self._run_adv("malformed_json")
        (self.root / "pending.json").unlink(missing_ok=True)
        (self.root / "receipts/plan_00.json").unlink(missing_ok=True)
        with self.assertRaisesRegex(Blocked, "Invalid/stale receipt"):
            self._run_adv("wrong_receipt_outputs")
        (self.root / "pending.json").unlink(missing_ok=True)
        (self.root / "paper/main.tex").write_text("orig", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "Audit inputs changed"):
            self._run_adv("edit_manuscript_during_audit", stage="audit:citation-inquisitor", round_no=1)
        (self.root / "pending.json").unlink(missing_ok=True)
        (self.root / "receipts/audit_citation-inquisitor_01.json").unlink(missing_ok=True)
        with self.assertRaisesRegex(Blocked, "Audit inputs changed|must lie under audits/round-01/"):
            self._run_adv("scratch_in_evidence", stage="audit:citation-inquisitor", round_no=1)

    def test_fuzz_path_containment_and_merge(self):
        for bad in ("../secret", "../../etc/passwd", "/abs/path", "C:\\Windows\\System32\\cmd.exe", "a/../../b"):
            with self.assertRaises(Blocked):
                inside(self.root, bad)
        rng = random.Random(42)
        records = []
        for _ in range(50):
            title = "".join(rng.choices(string.ascii_lowercase + " ", k=15)).strip()
            records.append({"title": title, "doi": f"10.1/{rng.randint(1, 10)}" if rng.random() > 0.3 else ""})
        merged = merge(records, skipped=[])
        self.assertTrue(all(r["id"].startswith("p_") for r in merged))

    def test_provider_edge_fixtures(self):
        # OpenAlex null title, missing authors, empty results
        resp = {"results": [{"id": "https://openalex.org/W1", "title": None, "locations": []}], "meta": {"next_cursor": None}}
        with patch("paperforge.literature.fetch", return_value=json.dumps(resp).encode()):
            rows, _ = openalex("q", 1)
        self.assertEqual(len(rows), 1)
        # arXiv empty feed & malformed Atom
        with patch("paperforge.literature.fetch", return_value=b'<feed xmlns="http://www.w3.org/2005/Atom"></feed>'):
            rows, _ = arxiv("q", 1)
        self.assertEqual(rows, [])
        with patch("paperforge.literature.fetch", return_value=b"<feed><broken"):
            with self.assertRaises(ET.ParseError):
                arxiv("q", 1)

    def test_golden_build_logs_pdflatex_tectonic_latexmk(self):
        pdflatex_log = (
            "Overfull \\hbox (0.8pt too wide) in paragraph at lines 5--6\n"
            "Overfull \\hbox (3.2pt too wide) in paragraph at lines 10--11\n"
            "LaTeX Font Warning: Font shape `OT1/cmr/m/n' undefined\n"
            "LaTeX Warning: Citation `missing2024' on page 1 undefined on input line 12.\n"
        )
        res = parse_build_logs(pdflatex_log, "", "Warning--empty year in k1\n", overfull_threshold_pt=1.0)
        self.assertEqual(len(res["problems"]), 3)
        self.assertEqual(len(res["warnings"]), 2)


if __name__ == "__main__":
    unittest.main()
