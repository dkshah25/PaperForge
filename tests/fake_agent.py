"""Synthetic contract fixture ONLY. This is not a writing/review agent."""
import ast
import hashlib
import json
import os
import re
import sys
from pathlib import Path
import pymupdf

prompt = sys.stdin.read()
root = Path(os.environ["PAPERFORGE_RUN"])
config = json.loads((root / "config.json").read_text())
round_no = int(re.search(r"^Round: (.+)$", prompt, re.M)[1])
stage = re.search(r"^Stage: (.+)$", prompt, re.M)[1]
digest = re.search(r"^Input digest: (.+)$", prompt, re.M)[1]
outputs = ast.literal_eval(re.search(r"^Required outputs \(relative to run directory\): (.+)$", prompt, re.M)[1])

def save(name, value):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(value) if isinstance(value, (dict, list)) else value)

def pdf(name):
    p = root / name
    p.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open(); page = doc.new_page()
    page.insert_text((72, 72), "SYNTHETIC TEST DOCUMENT. Not a research finding. " * 2)
    doc.save(p); doc.close()

for output in outputs:
    if output.endswith(".pdf"):
        if not (root / output).exists(): pdf(output)
    elif output.endswith(".json"):
        if not (root / output).exists(): save(output, {})
    else:
        save(output, "Synthetic test fixture.\n")
if stage == "plan":
    save("protocol.json", {"queries": ["fixture"], "paper_type": "research"})
elif stage == "screen":
    candidates = json.loads((root / "literature/candidates.json").read_text())
    save("literature/selection.json", {"decisions": [{"id": c["id"], "decision": "include", "reason": "fixture"} for c in candidates]})
elif stage == "evidence":
    corpus = json.loads((root / "literature/corpus.json").read_text())["records"]
    save("evidence/extraction_review.json", {"records": [{"id": c["id"], "pdf_sha256": c["sha256"], "status": "verified", "page_count_checked": 1, "problems": []} for c in corpus]})
    save("evidence/claims.json", {"claims": [{"id": "C1", "kind": "literature", "source_id": corpus[0]["id"], "locator": "p. 1", "text": "Synthetic full-text extraction fixture", "paraphrase": True, "support": "supported"}]})
elif stage == "draft":
    corpus = json.loads((root / "literature/corpus.json").read_text())["records"]
    save("paper/main.tex", r"\documentclass{article}\begin{document}Synthetic test fixture.\end{document}")
    save("paper/references.bib", "@article{fixture, title={Fixture}, author={Test Author}, year={2024}}\n")
    save("evidence/result_manifest.json", {"results": []})
    save("evidence/visual_checks.json", {"pages": [{"page": 1, "status": "pass", "notes": "ok"}]})
    save("evidence/readiness.json", {"unverified_claims": 0, "unverified_references": 0, "missing_extractions": 0, "coverage_complete": True})
    save("evidence/citation_ledger.json", {"references": [{"key": "fixture", "metadata_url": "https://example.org", "unresolvable_reason": "synthetic test fixture", "status": "verified", "claims": [{"claim_id": "C1", "support": "supported"}]}]})
elif stage == "repair":
    tex_path = root / "paper/main.tex"
    save("paper/main.tex", rf"\documentclass{{article}}\begin{{document}}Repaired synthetic test fixture round {round_no}.\end{{document}}")
    m_sha = hashlib.sha256(tex_path.read_bytes()).hexdigest()
    issues_path = root / "issues.json"
    fixes = []
    if issues_path.exists():
        ledger = json.loads(issues_path.read_text())
        for k, v in ledger.items():
            if v.get("status") != "resolved":
                iid = k.split("/", 1)[1] if "/" in k else k
                fixes.append({"issue_id": iid, "action": "repaired", "status": "fixed", "verification_evidence": "paper/main.tex"})
    save(outputs[0], {"fixes": fixes, "blockers": [], "changed_files": ["paper/main.tex"], "manuscript_sha256": m_sha})
elif stage.startswith("audit:"):
    skill = stage.split(":")[1]
    save(outputs[1], {"skill": skill, "input_digest": digest, "coverage_complete": True, "unverified_count": 0,
                     "checks": [{"name": "fixture contract", "status": "pass", "evidence_path": outputs[0], "reason": "synthetic fixture"}], "issues": ([{"id": "test-issue", "severity": "minor", "status": "open" if round_no == 1 else "resolved", "location": "paper/main.tex", "finding": "synthetic test defect", "evidence": "synthetic contract fixture", "fix": "change fixture"}] if config.get("fixture_fail_first") and skill == "citation-inquisitor" else [])})
save(str(Path(os.environ["PAPERFORGE_RECEIPT"]).relative_to(root)), {"stage": stage, "input_digest": digest, "outputs": outputs})
