import argparse
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
import pymupdf

from paperforge.cli import init
from paperforge.engine import build, run, snapshot
from paperforge.io import Blocked, read, write


class Phase1SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="snapshot-test",
            type="research", venue="", agent_command=None, max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)
        config = read(self.root / "config.json")
        if shutil.which("tectonic"):
            config["build_command"] = ["tectonic", "--keep-logs", "main.tex"]
        elif shutil.which("pdflatex"):
            config["build_command"] = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
        write(self.root / "config.json", config)

    def tearDown(self):
        self.temp.cleanup()

    def test_rebuild_identical_source_gives_identical_snapshot(self):
        config = read(self.root / "config.json")
        tex = self.root / "paper" / "main.tex"
        tex.write_text(r"\documentclass{article}\begin{document}Hello deterministic snapshot.\end{document}", encoding="utf-8")
        s0 = snapshot(self.root, config)
        build(self.root, config)
        s1 = snapshot(self.root, config)
        build(self.root, config)
        s2 = snapshot(self.root, config)
        self.assertEqual(s0, s1)
        self.assertEqual(s1, s2)
        # Editing main.tex changes snapshot
        tex.write_text(r"\documentclass{article}\begin{document}Changed source.\end{document}", encoding="utf-8")
        s3 = snapshot(self.root, config)
        self.assertNotEqual(s2, s3)

    def test_snapshot_prunes_ignored_directories(self):
        config = read(self.root / "config.json")
        ignored = self.repo / "node_modules" / "pkg"
        ignored.mkdir(parents=True)
        (ignored / "index.js").write_text("console.log(1);", encoding="utf-8")
        s1 = snapshot(self.root, config)
        (ignored / "index.js").write_text("console.log(2);", encoding="utf-8")
        s2 = snapshot(self.root, config)
        self.assertEqual(s1, s2)

    def test_repair_stagnation_triggers_when_agent_only_rebuilds(self):
        # Create a tiny helper script that only writes main.pdf, readiness.json, repairs/round-01.json and receipt
        agent = Path(self.temp.name) / "rebuild_only_agent.py"
        agent.write_text(
            """import ast, json, os, re, sys
from pathlib import Path
import pymupdf
prompt = sys.stdin.read()
root = Path(os.environ["PAPERFORGE_RUN"])
stage = re.search(r"^Stage: (.+)$", prompt, re.M)[1]
digest = re.search(r"^Input digest: (.+)$", prompt, re.M)[1]
outputs = ast.literal_eval(re.search(r"^Required outputs \\(relative to run directory\\): (.+)$", prompt, re.M)[1])
doc = pymupdf.open(); page = doc.new_page(); page.insert_text((72, 72), "Rebuilt PDF only " + os.urandom(4).hex())
(root / "paper").mkdir(parents=True, exist_ok=True)
doc.save(root / "paper/main.pdf"); doc.close()
(root / "repairs").mkdir(parents=True, exist_ok=True)
(root / outputs[0]).write_text(json.dumps({"fixes": [], "blockers": [], "manuscript_sha256": "abc"}))
(root / "evidence").mkdir(parents=True, exist_ok=True)
if not (root / "evidence/readiness.json").exists():
    (root / "evidence/readiness.json").write_text(json.dumps({"unverified_claims": 0, "unverified_references": 0, "missing_extractions": 0, "coverage_complete": True}, indent=2) + "\\n")
Path(os.environ["PAPERFORGE_RECEIPT"]).write_text(json.dumps({"stage": stage, "input_digest": digest, "outputs": outputs}))
""",
            encoding="utf-8",
        )
        config = read(self.root / "config.json")
        config["agent_command"] = [sys.executable, str(agent)]
        config["max_stagnant_rounds"] = 2
        write(self.root / "config.json", config)
        (self.root / "paper" / "main.tex").write_text(r"\documentclass{article}\begin{document}Static.\end{document}", encoding="utf-8")
        write(self.root / "evidence" / "readiness.json", {"unverified_claims": 0, "unverified_references": 0, "missing_extractions": 0, "coverage_complete": True})
        write(self.root / "state.json", {"stage": "repair", "round": 1, "status": "running", "clean_rounds": 0})
        # Round 1: stagnant_rounds becomes 1, advances to build -> audit (Wait: let's test repair directly by setting stage=repair twice)
        # Instead of running audit, let's set max_stagnant_rounds = 1 to verify stagnation triggers on first rebuild-only repair
        config["max_stagnant_rounds"] = 1
        write(self.root / "config.json", config)
        with self.assertRaisesRegex(Blocked, "no artifact changes"):
            run(self.root)


if __name__ == "__main__":
    unittest.main()
