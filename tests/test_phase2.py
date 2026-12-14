import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pymupdf

from paperforge.cli import init
from paperforge.engine import enforce_repair_contract
from paperforge.io import Blocked, read, sha, write
from paperforge.verify import (
    parse_bib_entries,
    parse_tex_citations,
    validate_visual_checks,
    verify_all,
    verify_citations,
    verify_cross_references_and_quotes,
    verify_doi_metadata,
)


class Phase2VerificationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="verify-test",
            type="research", venue="", agent_command=None, max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)

    def tearDown(self):
        self.temp.cleanup()

    def _pdf(self, path, text="Alpha beta gamma 42.5% accuracy."):
        path.parent.mkdir(parents=True, exist_ok=True)
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), text)
        doc.save(path)
        doc.close()

    def test_tex_and_bib_parsing_and_missing_keys(self):
        (self.root / "paper/main.tex").write_text(
            r"\documentclass{article}\begin{document}\cite{k1} \citep[p.~2]{k2,k3} \textcite{k4}\end{document}",
            encoding="utf-8",
        )
        (self.root / "paper/references.bib").write_text(
            "@article{k1, title={One}, author={Smith, A.}, year={2024}}\n"
            "@article{k2, title={Two}, author={Doe, J.}, year={2023}}\n"
            "@article{unused, title={Unused}, author={X}, year={2020}}\n",
            encoding="utf-8",
        )
        write(self.root / "evidence/citation_ledger.json", {
            "references": [
                {"key": "k1", "unresolvable_reason": "local", "status": "verified", "claims": [{"claim_id": "C1", "support": "supported"}]},
                {"key": "extra", "unresolvable_reason": "local", "status": "verified", "claims": [{"claim_id": "C1", "support": "supported"}]},
            ]
        })
        keys = parse_tex_citations(self.root / "paper")
        self.assertEqual(keys, {"k1", "k2", "k3", "k4"})
        bib = parse_bib_entries(self.root / "paper/references.bib")
        self.assertEqual(set(bib.keys()), {"k1", "k2", "unused"})
        failures, warnings, _ = verify_citations(self.root)
        self.assertTrue(any("missing from references.bib: k3" in f for f in failures))
        self.assertTrue(any("missing from citation_ledger.json: k2" in f for f in failures))
        self.assertTrue(any("citation_ledger.json key missing from references.bib: extra" in f for f in failures))
        self.assertTrue(any("Uncited BibTeX entry: unused" in w for w in warnings))

    def test_doi_verification_crossref_retraction_and_network_failure(self):
        cache = self.root / "evidence/.verify_cache"
        bib = {"title": "Deep Learning for Graphs", "author": "Smith, Alice", "year": "2024"}
        cr_ok = json.dumps({
            "message": {
                "title": ["Deep Learning for Graphs"],
                "author": [{"family": "Smith"}],
                "issued": {"date-parts": [[2024]]},
                "relation": {},
            }
        }).encode()
        res_ok = verify_doi_metadata("10.1000/ok", bib, cache, fetch_fn=lambda url: cr_ok)
        self.assertEqual(res_ok["status"], "verified")
        self.assertFalse(res_ok["is_retracted"])

        cr_ret = json.dumps({
            "message": {
                "title": ["Deep Learning for Graphs"],
                "author": [{"family": "Smith"}],
                "issued": {"date-parts": [[2024]]},
                "relation": {"is-retracted-by": [{"id": "10.1000/ret"}]},
            }
        }).encode()
        res_ret = verify_doi_metadata("10.1000/retracted", bib, cache, fetch_fn=lambda url: cr_ret)
        self.assertEqual(res_ret["status"], "retracted")
        self.assertTrue(res_ret["is_retracted"])

        def fail_net(url):
            raise Blocked("offline")

        res_net = verify_doi_metadata("10.1000/netfail", bib, cache, fetch_fn=fail_net)
        self.assertEqual(res_net["status"], "unverified")

    def test_cross_ref_visual_checks_readiness_and_quote_spot_check(self):
        config = read(self.root / "config.json")
        self._pdf(self.root / "paper/main.pdf")
        (self.root / "paper/main.tex").write_text(r"\cite{k1}", encoding="utf-8")
        (self.root / "paper/references.bib").write_text("@article{k1, title={T}, author={A}, year={2024}}\n", encoding="utf-8")
        write(self.root / "literature/corpus.json", {"records": [{"id": "p1", "status": "extracted"}]})
        write(self.root / "literature/json/p1.json", {
            "page_count": 1,
            "pages": [{"page": 1, "text": "We achieved 42.5% accuracy on the benchmark."}],
        })
        data_file = self.repo / "metrics.json"
        data_file.write_text('{"acc": 0.9}', encoding="utf-8")
        write(self.root / "evidence/result_manifest.json", {
            "results": [{"id": "R1", "claim_id": "C2", "file": "metrics.json", "sha256": sha(data_file)}]
        })
        write(self.root / "evidence/visual_checks.json", {"pages": [{"page": 1, "status": "pass"}]})
        write(self.root / "evidence/citation_ledger.json", {
            "references": [{"key": "k1", "unresolvable_reason": "local", "status": "verified", "claims": [{"claim_id": "C1", "support": "supported"}]}]
        })
        write(self.root / "evidence/claims.json", {
            "claims": [
                {"id": "C1", "kind": "literature", "source_id": "p1", "locator": "p. 1", "quote": "42.5% accuracy on the benchmark", "support": "supported"},
                {"id": "C2", "kind": "measured", "support": "supported"},
            ]
        })
        write(self.root / "evidence/readiness.json", {"unverified_claims": 0, "unverified_references": 0, "missing_extractions": 0, "coverage_complete": True})
        self.assertEqual(verify_all(self.root, config), [])

        # Break quote -> fails
        write(self.root / "evidence/claims.json", {
            "claims": [{"id": "C1", "kind": "literature", "source_id": "p1", "locator": "p. 1", "quote": "99.9% nonexistent quote", "support": "supported"}]
        })
        failures, _ = verify_cross_references_and_quotes(self.root, config)
        self.assertTrue(any("Quote spot-check failed" in f for f in failures))

        # Readiness mismatch -> fails
        write(self.root / "evidence/readiness.json", {"unverified_claims": 5, "unverified_references": 0, "missing_extractions": 0, "coverage_complete": True})
        all_f = verify_all(self.root, config)
        self.assertTrue(any("readiness mismatch" in f for f in all_f))

    def test_repair_contract_enforcement(self):
        config = read(self.root / "config.json")
        (self.root / "paper/main.tex").write_text("hello", encoding="utf-8")
        m_sha = sha(self.root / "paper/main.tex")
        write(self.root / "issues.json", {"citation-inquisitor/ISS-1": {"status": "open"}})
        write(self.root / "repairs/round-01.json", {
            "fixes": [], "changed_files": ["paper/main.tex"], "manuscript_sha256": m_sha
        })
        with self.assertRaisesRegex(Blocked, "missing fix entry for open issue 'ISS-1'"):
            enforce_repair_contract(self.root, config, 1, "snap1", "snap2")

        write(self.root / "repairs/round-01.json", {
            "fixes": [{"issue_id": "ISS-1", "status": "fixed", "verification_evidence": "paper/main.tex"}],
            "changed_files": ["paper/main.tex"],
            "manuscript_sha256": m_sha,
        })
        enforce_repair_contract(self.root, config, 1, "snap1", "snap2")


if __name__ == "__main__":
    unittest.main()
