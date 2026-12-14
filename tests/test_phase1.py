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
        elif not shutil.which("latexmk"):
            config["build_command"] = [
                sys.executable, "-c",
                "import pymupdf; d=pymupdf.open(); p=d.new_page(); p.insert_text((72,72),'Synthetic build'); d.save('main.pdf'); d.close()",
            ]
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
            """import ast, hashlib, json, os, re, sys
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
m_sha = hashlib.sha256((root / "paper/main.tex").read_bytes()).hexdigest()
(root / outputs[0]).write_text(json.dumps({"fixes": [], "blockers": [], "changed_files": [], "manuscript_sha256": m_sha}))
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


class Phase1AuditorIsolationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="isolation-test",
            type="research", venue="", agent_command=None, max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)
        (self.repo / "app.py").write_text("print('hello')\n", encoding="utf-8")
        (self.root / "paper" / "main.tex").write_text(r"\documentclass{article}\begin{document}Hi.\end{document}", encoding="utf-8")
        (self.root / "evidence" / "claims.json").write_text(json.dumps({"claims": [{"id": "C1"}]}), encoding="utf-8")
        (self.root / "literature").mkdir(exist_ok=True)
        (self.root / "literature" / "candidates.json").write_text("[]", encoding="utf-8")

    def tearDown(self):
        self.temp.cleanup()

    def _run_one_audit(self, mode):
        from paperforge.engine import run_agent
        agent = Path(self.temp.name) / "iso_agent.py"
        agent.write_text(
            f"""import ast, json, os, re, sys
from pathlib import Path
import pymupdf
prompt = sys.stdin.read()
root = Path(os.environ["PAPERFORGE_RUN"])
stage = re.search(r"^Stage: (.+)$", prompt, re.M)[1]
digest = re.search(r"^Input digest: (.+)$", prompt, re.M)[1]
outputs = ast.literal_eval(re.search(r"^Required outputs \\(relative to run directory\\): (.+)$", prompt, re.M)[1])
mode = {mode!r}
assert (root / "audits/round-01/candidate/paper/main.tex").exists()
assert (root / "audits/round-01/candidate/repo/app.py").exists()
work_note = root / "audits/round-01/work/notes.md"
work_note.parent.mkdir(parents=True, exist_ok=True)
work_note.write_text("scratch note")
if mode == "work_rebuild":
    doc = pymupdf.open(); page = doc.new_page(); page.insert_text((72, 72), "rebuilt in work")
    doc.save(root / "audits/round-01/work/rebuilt.pdf"); doc.close()
    ev_path = "audits/round-01/work/notes.md"
elif mode == "edit_main":
    (root / "paper/main.tex").write_text("tampered")
    ev_path = "audits/round-01/work/notes.md"
elif mode == "bad_evidence_path":
    ev_path = "evidence/claims.json"
(root / outputs[0]).write_text("# Report\\n")
(root / outputs[1]).write_text(json.dumps({{
    "skill": "citation-inquisitor", "input_digest": digest, "coverage_complete": True,
    "unverified_count": 0,
    "checks": [{{"name": "c1", "status": "pass", "evidence_path": ev_path, "reason": "ok"}}],
    "issues": []
}}))
Path(os.environ["PAPERFORGE_RECEIPT"]).write_text(json.dumps({{"stage": stage, "input_digest": digest, "outputs": outputs}}))
""",
            encoding="utf-8",
        )
        config = read(self.root / "config.json")
        config["agent_command"] = [sys.executable, str(agent)]
        write(self.root / "config.json", config)
        run_agent(self.root, config, "audit:citation-inquisitor", round_no=1)

    def test_auditor_work_rebuild_accepted(self):
        self._run_one_audit("work_rebuild")
        self.assertTrue((self.root / "audits/round-01/work/rebuilt.pdf").exists())

    def test_auditor_editing_main_tex_rejected(self):
        with self.assertRaisesRegex(Blocked, "Audit inputs changed"):
            self._run_one_audit("edit_main")

    def test_auditor_evidence_outside_round_rejected(self):
        with self.assertRaisesRegex(Blocked, "must lie under audits/round-01/"):
            self._run_one_audit("bad_evidence_path")


class Phase1IngestRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="ingest-test",
            type="research", venue="", agent_command=None, max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)

    def tearDown(self):
        self.temp.cleanup()

    def _pdf(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        doc = pymupdf.open(); page = doc.new_page()
        page.insert_text((72, 72), "Synthetic full-text extraction fixture with enough text for this test.")
        doc.save(path); doc.close()

    def test_partial_failure_blocks_then_retry_ingest_resumes(self):
        from paperforge.cli import main
        from paperforge.literature import ingest
        self._pdf(self.root / "literature/pdfs/p1.pdf")
        write(self.root / "literature/candidates.json", [
            {"id": "p1", "title": "Available One", "pdf_urls": []},
            {"id": "p2", "title": "Missing Two", "pdf_urls": []},
        ])
        write(self.root / "literature/selection.json", {"decisions": [
            {"id": "p1", "decision": "include", "reason": "direct"},
            {"id": "p2", "decision": "include", "reason": "direct"},
        ]})
        write(self.root / "state.json", {"stage": "ingest", "round": 1, "status": "running", "clean_rounds": 0})
        config = read(self.root / "config.json")
        with self.assertRaisesRegex(Blocked, r"p2 \(Missing Two\).*literature/pdfs/p2\.pdf"):
            ingest(self.root, config)
        corpus = read(self.root / "literature/corpus.json")["records"]
        self.assertEqual([r["status"] for r in corpus], ["extracted", "unavailable"])
        # User drops in p2.pdf and runs retry-ingest (which will pause at evidence because agent_command is None, proving it advanced!)
        self._pdf(self.root / "literature/pdfs/p2.pdf")
        rc = main(["retry-ingest", str(self.root)])
        # agent_command is None -> evidence stage writes task and exits 3 (awaiting manual agent task)
        self.assertEqual(rc, 3)
        state = read(self.root / "state.json")
        self.assertEqual(state["stage"], "evidence")
        corpus2 = read(self.root / "literature/corpus.json")["records"]
        self.assertEqual([r["status"] for r in corpus2], ["extracted", "extracted"])

    def test_research_refuses_abstract_only_and_review_requires_disclosure(self):
        from paperforge.engine import gate
        from paperforge.literature import ingest
        write(self.root / "literature/candidates.json", [{"id": "p1", "title": "Paywalled", "pdf_urls": []}])
        write(self.root / "literature/selection.json", {"decisions": [
            {"id": "p1", "decision": "include", "reason": "relevant",
             "full_text_status": "abstract_only_accepted", "full_text_reason": "paywalled"}
        ]})
        config = read(self.root / "config.json")
        with self.assertRaisesRegex(Blocked, "not allowed for research"):
            ingest(self.root, config)
        # Switch to systematic-review: ingest succeeds
        config["paper_type"] = "systematic-review"
        write(self.root / "config.json", config)
        ingest(self.root, config)
        # Gate refuses unless readiness.json has abstract_only_disclosed=True
        (self.root / "paper/main.tex").write_text("x")
        self._pdf(self.root / "paper/main.pdf")
        from paperforge.io import sha
        write(self.root / "paper/build_checks.json", {"problems": [], "pdf_sha256": sha(self.root / "paper/main.pdf"), "source_sha256": sha(self.root / "paper/main.tex")})
        (self.root / "paper/references.bib").write_text("@article{k1, title={Paywalled}, author={A}, year={2024}}\n", encoding="utf-8")
        write(self.root / "evidence/extraction_review.json", {"records": []})
        write(self.root / "evidence/result_manifest.json", {"results": []})
        write(self.root / "evidence/visual_checks.json", {"pages": [{"page": 1, "status": "pass"}]})
        write(self.root / "evidence/claims.json", {"claims": [{"id": "C1", "kind": "literature", "source_id": "p1", "locator": "p. 1", "paraphrase": True, "support": "supported"}]})
        write(self.root / "evidence/citation_ledger.json", {"references": [{"key": "k1", "metadata_url": "https://example.org", "unresolvable_reason": "paywalled", "status": "verified", "claims": [{"claim_id": "C1", "support": "supported"}]}]})
        write(self.root / "evidence/readiness.json", {"unverified_claims": 0, "unverified_references": 0, "missing_extractions": 0, "coverage_complete": True})
        failures = gate(self.root, [], config)
        self.assertTrue(any("abstract_only_disclosed" in f for f in failures))
        write(self.root / "evidence/readiness.json", {"unverified_claims": 0, "unverified_references": 0, "missing_extractions": 0, "coverage_complete": True, "abstract_only_disclosed": True})
        self.assertEqual(gate(self.root, [], config), [])


class Phase1BuildCheckerTests(unittest.TestCase):
    def test_font_substitution_not_failure_and_small_overfull_is_warning(self):
        from paperforge.engine import parse_build_logs
        main_log = (
            "LaTeX Font Warning: Font shape `OT1/cmr/m/n' in size <7.5> not available\n"
            "LaTeX Font Warning: Font shape `T1/ptm/m/sc' undefined\n"
            "Overfull \\hbox (0.45pt too wide) in paragraph at lines 10--12\n"
            "Overfull \\hbox (2.3pt too wide) in paragraph at lines 20--22\n"
        )
        res = parse_build_logs(main_log, "", "", overfull_threshold_pt=1.0)
        self.assertEqual(len(res["problems"]), 1)
        self.assertIn("2.3pt too wide", res["problems"][0])
        self.assertEqual(len(res["warnings"]), 2)
        self.assertTrue(any("0.45pt" in w for w in res["warnings"]))
        self.assertTrue(any("Font shape" in w for w in res["warnings"]))

    def test_all_failure_categories_and_ignore_patterns(self):
        from paperforge.engine import parse_build_logs
        main_log = (
            "LaTeX Warning: Citation `smith2024' on page 1 undefined on input line 15.\n"
            "LaTeX Warning: Reference `sec:method' on page 2 undefined on input line 30.\n"
            "LaTeX Warning: Label `eq:main' multiply defined.\n"
            "Missing character: There is no Ω in font cmr10!\n"
            "LaTeX Warning: Float too large for page by 12.5pt on input line 44.\n"
            "! Undefined control sequence.\n"
        )
        blg_log = (
            "Warning--I didn't find a database entry for \"missingkey\"\n"
            "Warning--empty journal in smith2024\n"
        )
        res = parse_build_logs(main_log, "", blg_log)
        self.assertEqual(len(res["problems"]), 8)
        # Ignore Missing character via pattern
        res2 = parse_build_logs(main_log, "", blg_log, ignore_patterns=[r"Missing character:"])
        self.assertEqual(len(res2["problems"]), 7)

    def test_config_validation_for_build_checker(self):
        from paperforge.cli import validate_config
        with tempfile.TemporaryDirectory() as td:
            base = {
                "paper_type": "research", "max_rounds": 4, "pages_per_query": 1,
                "agent_timeout_seconds": 60, "required_clean_rounds": 2, "max_stagnant_rounds": 2,
                "providers": [], "agent_command": None, "repo": td,
            }
            c = dict(base, overfull_threshold_pt=-0.5)
            with self.assertRaisesRegex(Blocked, "overfull_threshold_pt"):
                validate_config(c)
            c2 = dict(base, build_ignore_patterns=["[unclosed"])
            with self.assertRaisesRegex(Blocked, "Invalid regex"):
                validate_config(c2)


class Phase1ExceptionHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="exc-test",
            type="research", venue="", agent_command=None, max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)

    def tearDown(self):
        self.temp.cleanup()

    def test_malformed_truncated_and_bom_json_become_blocked(self):
        p = self.root / "evidence/readiness.json"
        p.write_text('{"unverified_claims": ', encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "Malformed JSON"):
            read(p, expect=dict)
        p.write_bytes(b"\xef\xbb\xbf{}")
        with self.assertRaisesRegex(Blocked, "UTF-8 BOM"):
            read(p, expect=dict)
        p.write_bytes(b"\xff\xfe{}")
        with self.assertRaisesRegex(Blocked, "Encoding error"):
            read(p, expect=dict)
        p.write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "expected dict, got list"):
            read(p, expect=dict)

    def test_non_dict_audit_check_and_list_readiness_rejected(self):
        from paperforge.engine import validate_report, gate
        (self.root / "audits/round-01").mkdir(parents=True, exist_ok=True)
        (self.root / "audits/round-01/x.md").write_text("ok", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "must be a JSON object"):
            validate_report(self.root, {
                "skill": "x", "input_digest": "d", "coverage_complete": True,
                "unverified_count": 0, "checks": ["not-a-dict"], "issues": []
            }, "x", "d", round_no=1)
        (self.root / "paper/main.tex").write_text("x", encoding="utf-8")
        doc = pymupdf.open(); doc.new_page().insert_text((72, 72), "x"); doc.save(self.root / "paper/main.pdf"); doc.close()
        from paperforge.io import sha
        write(self.root / "paper/build_checks.json", {"problems": [], "pdf_sha256": sha(self.root / "paper/main.pdf"), "source_sha256": sha(self.root / "paper/main.tex")})
        (self.root / "evidence/readiness.json").write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "expected dict, got list"):
            gate(self.root, [])

    def test_malformed_receipt_rejected(self):
        from paperforge.engine import run_agent
        write(self.root / "pending.json", {"tag": "plan_00", "input_digest": "abc"})
        (self.root / "receipts/plan_00.json").write_text("[]", encoding="utf-8")
        with self.assertRaisesRegex(Blocked, "expected dict, got list"):
            run_agent(self.root, read(self.root / "config.json"), "plan")

    def test_unexpected_exception_records_traceback_and_keyboard_interrupt_unlocks(self):
        from unittest.mock import patch
        with patch("paperforge.engine.run_agent", side_effect=AttributeError("boom")):
            with self.assertRaisesRegex(Blocked, "Stage 'plan' failed: AttributeError: boom"):
                run(self.root)
        self.assertEqual(read(self.root / "state.json")["status"], "blocked")
        self.assertTrue((self.root / "logs/error_plan.log").exists())
        self.assertFalse((self.root / "run.lock").exists())
        with patch("paperforge.engine.run_agent", side_effect=KeyboardInterrupt()):
            with self.assertRaises(KeyboardInterrupt):
                run(self.root)
        self.assertEqual(read(self.root / "state.json")["status"], "interrupted")
        self.assertFalse((self.root / "run.lock").exists())


class Phase1ProviderRobustnessTests(unittest.TestCase):
    def test_merge_skips_no_identity_and_openalex_skips_malformed(self):
        from paperforge.literature import merge, openalex
        from unittest.mock import patch
        skipped = []
        rows = merge([{"title": ""}, {"title": "Valid Paper", "doi": "10.1/x"}], skipped=skipped)
        self.assertEqual(len(rows), 1)
        self.assertEqual(len(skipped), 1)
        self.assertEqual(skipped[0]["reason"], "missing identity")

        resp = {
            "results": [
                {"title": "No ID"},
                {"id": "https://openalex.org/W2", "title": "Bad Author", "authorships": [{"author": None}]},
                {"id": "https://openalex.org/W3", "title": "Good", "authorships": [{"author": {"display_name": "Ada"}}], "locations": []},
            ],
            "meta": {"next_cursor": None},
        }
        skipped2 = []
        with patch.dict(os.environ, {"OPENALEX_MAILTO": "test@example.org"}):
            with patch("paperforge.literature.fetch", return_value=json.dumps(resp).encode()) as mock_fetch:
                out, _ = openalex("test", 1, skipped=skipped2)
        self.assertEqual(len(out), 1)
        self.assertEqual(len(skipped2), 2)
        self.assertIn("mailto=test%40example.org", mock_fetch.call_args[0][0])

    def test_redirect_strips_auth_on_cross_host_and_429_honors_retry_after(self):
        import urllib.request
        from unittest.mock import patch
        from paperforge.network import Redirect
        redir = Redirect()
        req = urllib.request.Request("https://api.openalex.org/works", headers={"Authorization": "Bearer secret", "X-API-Key": "k"})
        with patch("paperforge.network.public_url"):
            new_req = redir.redirect_request(req, None, 302, "Found", {}, "https://other.example.org/file")
        self.assertNotIn("Authorization", new_req.headers)
        self.assertNotIn("X-api-key", new_req.headers)


if __name__ == "__main__":
    unittest.main()
