import argparse
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import pymupdf

from paperforge.cli import init
from paperforge.io import read, write
from paperforge.literature import extract, merge, openalex, prepare_screening_batches, reconstruct_abstract, unpaywall_lookup


class Phase4LiteratureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name) / "repo"
        self.repo.mkdir()
        self.root = self.repo / ".paperforge" / "paper"
        args = argparse.Namespace(
            repo=str(self.repo), run_dir=None, name="paper", topic="graph neural networks",
            type="systematic-review", venue="", agent_command=None, max_rounds=8, pages_per_query=1, ocr=False,
        )
        init(args)

    def tearDown(self):
        self.temp.cleanup()

    def test_reconstruct_abstract_and_cross_identity_merge(self):
        self.assertEqual(reconstruct_abstract({"Hello": [0], "world": [1]}), "Hello world")
        rows = merge([
            {"title": "Graph Nets", "authors": ["Alice Smith"], "year": 2024, "arxiv_id": "2401.00001v1", "abstract": "Abs"},
            {"title": "Graph Nets", "authors": ["Alice Smith"], "year": 2024, "doi": "10.1000/gn", "venue": "ICML", "citation_count": 10},
        ])
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["match_reason"], "cross_identity_title_author_year")
        self.assertEqual(rows[0]["abstract"], "Abs")
        self.assertEqual(rows[0]["venue"], "ICML")

    def test_openalex_captures_rich_metadata(self):
        resp = {
            "results": [{
                "id": "https://openalex.org/W1",
                "title": "Test",
                "doi": "https://doi.org/10.1/t",
                "publication_year": 2024,
                "authorships": [{"author": {"display_name": "Ada Lovelace"}}],
                "abstract_inverted_index": {"Deep": [0], "nets": [1]},
                "primary_location": {"source": {"display_name": "NeurIPS"}},
                "type": "article",
                "cited_by_count": 42,
                "is_retracted": False,
                "language": "en",
                "locations": [{"is_oa": True, "pdf_url": "https://example.org/p.pdf", "license": "cc-by"}],
            }],
            "meta": {"next_cursor": None},
        }
        with patch("paperforge.literature.fetch", return_value=json.dumps(resp).encode()):
            rows, _ = openalex("nets", 1)
        self.assertEqual(rows[0]["abstract"], "Deep nets")
        self.assertEqual(rows[0]["venue"], "NeurIPS")
        self.assertEqual(rows[0]["citation_count"], 42)
        self.assertEqual(rows[0]["license"], "cc-by")

    def test_screening_batches_ranking_and_cap(self):
        write(self.root / "protocol.json", {"queries": ["graph neural"]})
        cands = [{"id": f"p{i}", "title": "Other" if i < 5 else "Graph neural", "citation_count": i, "year": 2024} for i in range(10)]
        write(self.root / "literature/candidates.json", cands)
        config = read(self.root / "config.json")
        config["max_candidates"] = 4
        config["screening_batch_size"] = 2
        batches = prepare_screening_batches(self.root, config)
        self.assertEqual(len(batches), 2)
        meta = read(self.root / "literature/screening_meta.json")
        self.assertEqual(meta["discarded_count"], 6)

    def test_extract_emits_compact_md_and_gzip(self):
        pdf = self.repo / "p.pdf"
        doc = pymupdf.open()
        doc.new_page().insert_text((72, 72), "Table 1 shows results on the benchmark dataset.")
        doc.save(pdf)
        doc.close()
        out = self.root / "literature/json/p1.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        extract(pdf, out, "p1")
        self.assertTrue((self.root / "literature/text/p1.md").exists())
        self.assertTrue((self.root / "literature/json/p1.json.gz").exists())
        md = (self.root / "literature/text/p1.md").read_text(encoding="utf-8")
        self.assertIn("## Page 1", md)
        self.assertIn("[TABLE DETECTED", md)

    def test_unpaywall_lookup(self):
        payload = json.dumps({"best_oa_location": {"url_for_pdf": "https://oa.example.org/a.pdf"}}).encode()
        urls = unpaywall_lookup("10.1000/a", "me@example.org", fetch_fn=lambda u: payload)
        self.assertEqual(urls, ["https://oa.example.org/a.pdf"])


if __name__ == "__main__":
    unittest.main()
