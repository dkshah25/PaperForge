import argparse
import json
import os
import socket
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from paperforge.cli import doctor, init, main
from paperforge.engine import run
from paperforge.io import Blocked, lock, read, write


class Phase5OperationsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="p5-test",
            type="research", venue="", agent_command=None, agent_command_file=None,
            max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)

    def tearDown(self):
        self.temp.cleanup()

    def test_lock_liveness_auto_clears_dead_pid_and_force_unlock(self):
        lock_path = self.root / "run.lock"
        lock_path.write_text(json.dumps({"pid": 999999, "hostname": socket.gethostname(), "started_at": "2020-01-01"}), encoding="utf-8")
        with lock(self.root):
            self.assertTrue(lock_path.exists())
        self.assertFalse(lock_path.exists())

        lock_path.write_text(json.dumps({"pid": os.getpid(), "hostname": "other-host", "started_at": "2020-01-01"}), encoding="utf-8")
        with self.assertRaises(Blocked):
            with lock(self.root):
                pass
        with lock(self.root, force_unlock=True):
            self.assertTrue(lock_path.exists())

    def test_distinct_exit_codes_and_git_exclude_and_agent_command_file(self):
        # Exit code 3 for manual agent task
        self.assertEqual(main(["run", str(self.root)]), 3)
        # Git exclude
        git_repo = Path(self.temp.name) / "gitrepo"
        (git_repo / ".git").mkdir(parents=True)
        cmd_file = Path(self.temp.name) / "agent.json"
        cmd_file.write_text(json.dumps([sys.executable, "-c", "pass"]), encoding="utf-8")
        self.assertEqual(main(["init", "--repo", str(git_repo), "--agent-command-file", str(cmd_file)]), 0)
        excl = (git_repo / ".git/info/exclude").read_text(encoding="utf-8")
        self.assertIn(".paperforge/", excl)

    def test_doctor_and_export_manifest_and_incomplete_status(self):
        rep = doctor(self.root, read(self.root / "config.json"), check_network=False)
        self.assertIn("python", rep)
        self.assertIn("pymupdf", rep)
        self.assertTrue((self.root / "doctor_report.json").exists())

        write(self.root / "evidence/claims.json", {"claims": []})
        out_zip = self.repo / "out.zip"
        self.assertEqual(main(["export", str(self.root), "--out", str(out_zip), "--include-evidence"]), 0)
        with zipfile.ZipFile(out_zip) as z:
            names = set(z.namelist())
            self.assertIn("MANIFEST.json", names)
            self.assertIn("limitations.md", names)
            self.assertIn("evidence/claims.json", names)
            manifest = json.loads(z.read("MANIFEST.json"))
            self.assertEqual(manifest["export_status"], "incomplete")

    def test_atomic_stage_commit_resumes_without_rerunning_agent(self):
        counter_file = Path(self.temp.name) / "count.txt"
        agent = Path(self.temp.name) / "count_agent.py"
        agent.write_text(
            f"""import ast, json, os, re, sys
from pathlib import Path
c = Path({str(counter_file)!r})
c.write_text(str(int(c.read_text()) + 1 if c.exists() else 1))
prompt = sys.stdin.read()
root = Path(os.environ["PAPERFORGE_RUN"])
stage = re.search(r"^Stage: (.+)$", prompt, re.M)[1]
digest = re.search(r"^Input digest: (.+)$", prompt, re.M)[1]
outputs = ast.literal_eval(re.search(r"^Required outputs \\(relative to run directory\\): (.+)$", prompt, re.M)[1])
for o in outputs:
    p = root / o
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({{"queries": ["q"]}}) if o.endswith(".json") else "ok\\n")
Path(os.environ["PAPERFORGE_RECEIPT"]).write_text(json.dumps({{"stage": stage, "input_digest": digest, "outputs": outputs}}))
""",
            encoding="utf-8",
        )
        cfg = read(self.root / "config.json")
        cfg["agent_command"] = [sys.executable, str(agent)]
        cfg["providers"] = []
        write(self.root / "config.json", cfg)
        # Inject crash when writing state.json after plan receipt
        orig_write = write
        calls = {"n": 0}

        def crash_on_state(path, val):
            if Path(path).name == "state.json" and val.get("stage") == "discover":
                calls["n"] += 1
                if calls["n"] == 1:
                    raise RuntimeError("simulated crash before state commit")
            return orig_write(path, val)

        with patch("paperforge.engine.write", side_effect=crash_on_state):
            with self.assertRaisesRegex(Blocked, "simulated crash"):
                run(self.root)
        # pending.json must still exist
        self.assertTrue((self.root / "pending.json").exists())
        self.assertEqual(counter_file.read_text(), "1")
        # Resume: plan must NOT re-run agent (counter stays 1 for plan, then 2 for screen)
        with self.assertRaises(Blocked):
            run(self.root)
        self.assertEqual(counter_file.read_text(), "1")


if __name__ == "__main__":
    unittest.main()
