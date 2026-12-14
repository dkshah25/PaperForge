import argparse
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pymupdf
from paperforge.cli import init, main, validate_config
from paperforge.engine import run, snapshot, gate, update_ledger, validate_report
from paperforge.io import Blocked, read, write, inside, lock, sha
from paperforge.literature import merge, extract, discover, ingest, openalex, arxiv
from paperforge.network import public_url

class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"; self.repo.mkdir()
        self.root = self.repo / ".paperforge/paper"
        self.args = argparse.Namespace(repo=str(self.repo), run_dir=None, name="paper", topic="fixture",
            type="research", venue="", agent_command=None, max_rounds=8, pages_per_query=1, ocr=False)
        init(self.args)

    def tearDown(self):
        self.temp.cleanup()

    def fixture_pdf(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        doc = pymupdf.open(); page = doc.new_page()
        page.insert_text((72, 72), "Synthetic full-text extraction fixture with enough text for this test.")
        doc.save(path); doc.close()

    def full_run(self, **overrides):
        source = self.repo / "source.pdf"; self.fixture_pdf(source)
        self.assertEqual(main(["import-pdf", str(self.root), str(source), "--title", "Fixture"]), 0)
        config = read(self.root / "config.json")
        config["providers"] = []
        import shutil
        if shutil.which("tectonic"):
            config["build_command"] = ["tectonic", "--keep-logs", "main.tex"]
        elif shutil.which("pdflatex"):
            config["build_command"] = ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"]
        elif not shutil.which("latexmk"):
            config["build_command"] = [
                sys.executable, "-c",
                "import pymupdf; d=pymupdf.open(); p=d.new_page(); p.insert_text((72,72),'Synthetic build'); d.save('main.pdf'); d.close()",
            ]
        config["agent_command"] = [sys.executable, str(Path(__file__).with_name("fake_agent.py"))]
        config.update(overrides)
        write(self.root / "config.json", config)
        return run(self.root)

    def test_full_offline_two_rounds(self):
        state = self.full_run()
        self.assertEqual(state["status"], "ready_for_author_review")
        self.assertEqual(state["clean_rounds"], 2)
        self.assertEqual(len(list((self.root / "audits").glob("round-*/*.md"))), 10)
        self.assertEqual(run(self.root)["final_digest"], state["final_digest"])

    def test_repair_then_two_clean_rounds(self):
        state = self.full_run(fixture_fail_first=True)
        self.assertEqual(state["round"], 3)
        self.assertEqual(state["clean_rounds"], 2)
        self.assertEqual(read(self.root / "issues.json")["citation-inquisitor/test-issue"]["status"], "resolved")

    def test_round_budget_preserves_blocked_state(self):
        with self.assertRaisesRegex(Blocked, "budget"):
            self.full_run(max_rounds=1)
        self.assertEqual(read(self.root / "state.json")["status"], "blocked")

    def test_manual_pause(self):
        with self.assertRaisesRegex(Blocked, "Agent task ready"):
            run(self.root)
        self.assertTrue((self.root / "tasks/plan_00.md").exists())
        self.assertEqual(read(self.root / "state.json")["stage"], "plan")

    def test_post_pass_edit_requires_recheck(self):
        self.full_run()
        (self.root / "paper/main.tex").write_text(r"\documentclass{article}\begin{document}Changed fixture.\end{document}")
        with self.assertRaisesRegex(Blocked, "changed after"):
            run(self.root)
        self.assertEqual(main(["recheck", str(self.root)]), 0)
        self.assertEqual(run(self.root)["status"], "ready_for_author_review")

    def test_missing_extraction_blocks_gate(self):
        self.full_run()
        review = read(self.root / "evidence/extraction_review.json")
        review["records"][0]["status"] = "partial"
        write(self.root / "evidence/extraction_review.json", review)
        self.assertTrue(any("extraction" in x for x in gate(self.root, [])))

    def test_bad_citation_blocks_gate(self):
        self.full_run()
        refs = read(self.root / "evidence/citation_ledger.json")
        refs["references"][0]["claims"][0]["support"] = "partial"
        write(self.root / "evidence/citation_ledger.json", refs)
        self.assertIn("unverified citation ledger", gate(self.root, []))

    def test_issue_cannot_disappear(self):
        report = {"skill": "fixture", "issues": [{"id": "A", "status": "open"}]}
        self.assertEqual(update_ledger(self.root, [report], 1), ["fixture/A"])
        self.assertEqual(update_ledger(self.root, [{"skill": "fixture", "issues": []}], 2), ["fixture/A"])
        report["issues"][0]["status"] = "resolved"
        self.assertEqual(update_ledger(self.root, [report], 3), [])

    def test_stale_report_rejected(self):
        with self.assertRaisesRegex(Blocked, "stale"):
            validate_report(self.root, {"skill": "x", "input_digest": "old"}, "x", "new")

    def test_empty_checks_rejected(self):
        with self.assertRaisesRegex(Blocked, "actual checks"):
            validate_report(self.root, {"skill": "x", "input_digest": "d", "coverage_complete": True,
                "unverified_count": 0, "checks": [], "issues": []}, "x", "d")

    def test_path_escape(self):
        with self.assertRaises(Blocked): inside(self.root, "../outside")

    def test_symlink_escape(self):
        try:
            (self.root / "escape").symlink_to(self.repo, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Symlink creation requires elevated privileges on Windows")
            raise
        with self.assertRaises(Blocked): inside(self.root, "escape/source")

    def test_lock(self):
        with lock(self.root):
            with self.assertRaises(Blocked):
                with lock(self.root): pass
        self.assertFalse((self.root / "run.lock").exists())

    def test_doi_dedup(self):
        rows = merge([{"title": "A", "doi": "https://doi.org/10.1/ABC", "pdf_urls": ["one"]},
                      {"title": "B", "doi": "10.1/abc", "pdf_urls": ["two"]}])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["pdf_urls"], ["one", "two"])

    def test_extract_pages(self):
        source = self.repo / "source.pdf"; self.fixture_pdf(source)
        result = extract(source, self.root / "literature/p.json", "p")
        self.assertEqual(result["quality"], "needs_semantic_review")
        self.assertEqual(result["page_count"], 1)
        self.assertIn("Synthetic", result["pages"][0]["text"])
        self.assertTrue((self.root / "literature/p_pages/page_0001.png").exists())

    def test_unavailable_included_stays_visible(self):
        write(self.root / "literature/candidates.json", [{"id": "p", "title": "inaccessible", "pdf_urls": []}])
        write(self.root / "literature/selection.json", {"decisions": [{"id": "p", "decision": "include", "reason": "relevant"}]})
        with self.assertRaises(Blocked): ingest(self.root, read(self.root / "config.json"))
        self.assertEqual(read(self.root / "literature/corpus.json")["records"][0]["status"], "unavailable")

    def test_every_candidate_requires_screening(self):
        write(self.root / "literature/candidates.json", [{"id": "p", "title": "a"}])
        write(self.root / "literature/selection.json", {"decisions": []})
        with self.assertRaisesRegex(Blocked, "every candidate"):
            ingest(self.root, read(self.root / "config.json"))

    def test_paper_id_cannot_escape(self):
        write(self.root / "literature/candidates.json", [{"id": "../../evil", "title": "a"}])
        write(self.root / "literature/selection.json", {"decisions": [{"id": "../../evil", "decision": "include", "reason": "test"}]})
        with self.assertRaisesRegex(Blocked, "Invalid paper ID"):
            ingest(self.root, read(self.root / "config.json"))

    def test_network_private_address_blocked(self):
        with self.assertRaises(Blocked): public_url("http://127.0.0.1/internal")
        with self.assertRaises(Blocked): public_url("file:///etc/passwd")

    def test_config_rejects_shell_string(self):
        c = read(self.root / "config.json"); c["agent_command"] = "echo dangerous"
        with self.assertRaises(Blocked): validate_config(c)

    def test_provider_failure_visible(self):
        write(self.root / "protocol.json", {"queries": ["fixture"]})
        write(self.root / "literature/additional.json", [{"title": "local fixture"}])
        c = read(self.root / "config.json"); c["providers"] = ["openalex"]
        with patch("paperforge.literature.openalex", side_effect=Blocked("rate limited")):
            discover(self.root, c)
        self.assertEqual(len(read(self.root / "literature/search_log.json")["failures"]), 1)

    def test_openalex_pagination_fixture(self):
        response = {"results": [{"id": "https://openalex.org/W1", "title": "A", "locations": []}], "meta": {"next_cursor": None}}
        with patch("paperforge.literature.fetch", return_value=json.dumps(response).encode()):
            rows, logs = openalex("a", 2)
        self.assertEqual(len(rows), 1); self.assertEqual(len(logs), 1)

    def test_arxiv_fixture(self):
        xml = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>https://arxiv.org/abs/1234.5678v1</id><title> Test </title><published>2024-01-01</published><link title="pdf" href="http://arxiv.org/pdf/1234.5678v1"/></entry></feed>'
        with patch("paperforge.literature.fetch", return_value=xml): rows, logs = arxiv("test", 2)
        self.assertEqual(rows[0]["publication_status"], "preprint")
        self.assertTrue(rows[0]["pdf_urls"][0].startswith("https:"))

    def test_export_excludes_full_text(self):
        self.full_run()
        dest = self.repo / "export.zip"
        self.assertEqual(main(["export", str(self.root), "--out", str(dest)]), 0)
        import zipfile
        with zipfile.ZipFile(dest) as z:
            self.assertIn("paper/main.pdf", z.namelist())
            self.assertFalse(any(n.startswith("literature/") for n in z.namelist()))

if __name__ == "__main__": unittest.main()
