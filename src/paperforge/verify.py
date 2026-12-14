from __future__ import annotations
import difflib
import hashlib
import json
import re
import urllib.parse
from pathlib import Path

from .io import Blocked, inside, now, read, sha, write
from .network import fetch

_CITE_RE = re.compile(
    r"\\(?:cite|citep|citet|parencite|textcite|autocite|nocite)\*?(?:\[[^\]]*\])*\s*\{([^}]+)\}"
)
_BIB_ENTRY_RE = re.compile(r"@([a-zA-Z]+)\s*\{\s*([^,\s]+)\s*,", re.MULTILINE)
_PAGE_RE = re.compile(r"(?:p\.?|page)\s*(\d+)", re.I)
_QUOTE_SPAN_RE = re.compile(r'"([^"]{6,})"')
_NUMERIC_RE = re.compile(r"(?<![A-Za-z0-9.])\d+(?:\.\d+)?%?")


def _norm(text: str) -> str:
    text = re.sub(r"-\s*\n\s*", "", text or "")
    return re.sub(r"\s+", " ", text).strip().lower()


def parse_tex_citations(paper_dir: Path) -> set[str]:
    keys: set[str] = set()
    if not paper_dir.exists():
        return keys
    for tex in sorted(paper_dir.glob("*.tex")):
        content = tex.read_text(encoding="utf-8", errors="replace")
        for m in _CITE_RE.finditer(content):
            for k in m.group(1).split(","):
                k = k.strip()
                if k:
                    keys.add(k)
    return keys


def parse_bib_entries(bib_path: Path) -> dict[str, dict]:
    entries: dict[str, dict] = {}
    if not bib_path.is_file():
        return entries
    text = bib_path.read_text(encoding="utf-8", errors="replace")
    matches = list(_BIB_ENTRY_RE.finditer(text))
    for idx, m in enumerate(matches):
        entry_type = m.group(1).lower()
        if entry_type in {"string", "preamble", "comment"}:
            continue
        key = m.group(2).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        body = text[start:end]
        fields: dict[str, str] = {}
        for fm in re.finditer(r"([a-zA-Z_][a-zA-Z0-9_-]*)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|(\d+))", body):
            val = fm.group(2) if fm.group(2) is not None else (fm.group(3) if fm.group(3) is not None else fm.group(4))
            fields[fm.group(1).lower()] = " ".join((val or "").split())
        entries[key] = {"type": entry_type, **fields}
    return entries


def _first_author_surname(author_str: str) -> str:
    if not author_str:
        return ""
    first = author_str.split(" and ")[0].strip()
    if "," in first:
        return first.split(",", 1)[0].strip().lower()
    parts = first.split()
    return parts[-1].strip().lower() if parts else ""


def _fuzzy_match(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _norm(a), _norm(b)).ratio()


def verify_doi_metadata(doi: str, bib_entry: dict, cache_dir: Path, fetch_fn=fetch) -> dict:
    clean_doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi.strip(), flags=re.I)
    cache_dir.mkdir(parents=True, exist_ok=True)
    cache_file = cache_dir / (hashlib.sha256(clean_doi.lower().encode()).hexdigest()[:24] + ".json")
    if cache_file.exists():
        return read(cache_file, expect=dict)

    result = {
        "doi": clean_doi,
        "status": "unverified",
        "is_retracted": False,
        "provider": None,
        "checked_at": now(),
        "reason": "",
    }
    meta = None
    # 1. Crossref
    try:
        cr_url = "https://api.crossref.org/works/" + urllib.parse.quote(clean_doi, safe="/")
        cr_raw = json.loads(fetch_fn(cr_url))
        msg = cr_raw.get("message", {}) if isinstance(cr_raw, dict) else {}
        if msg:
            titles = msg.get("title") or []
            authors = msg.get("author") or []
            issued = (msg.get("issued") or {}).get("date-parts") or [[None]]
            rel = msg.get("relation") or {}
            retracted = bool(rel.get("is-retracted-by")) or any(
                isinstance(u, dict) and u.get("type") == "retraction" for u in (msg.get("update-to") or [])
            )
            meta = {
                "provider": "crossref",
                "title": titles[0] if titles else "",
                "first_author": (authors[0].get("family") or "") if authors and isinstance(authors[0], dict) else "",
                "year": str(issued[0][0]) if issued and issued[0] and issued[0][0] else "",
                "is_retracted": retracted,
            }
    except Exception as exc:
        result["reason"] = f"crossref: {exc}"

    # 2. Fallback OpenAlex
    if meta is None:
        try:
            oa_url = "https://api.openalex.org/works/" + urllib.parse.quote("https://doi.org/" + clean_doi, safe=":/")
            oa_raw = json.loads(fetch_fn(oa_url))
            if isinstance(oa_raw, dict) and oa_raw.get("id"):
                auths = oa_raw.get("authorships") or []
                first_name = ""
                if auths and isinstance(auths[0], dict) and isinstance(auths[0].get("author"), dict):
                    first_name = _first_author_surname(auths[0]["author"].get("display_name", ""))
                meta = {
                    "provider": "openalex",
                    "title": oa_raw.get("title") or "",
                    "first_author": first_name,
                    "year": str(oa_raw.get("publication_year") or ""),
                    "is_retracted": bool(oa_raw.get("is_retracted", False)),
                }
        except Exception as exc:
            result["reason"] = (result["reason"] + "; " if result["reason"] else "") + f"openalex: {exc}"

    if meta is None:
        return result

    result["provider"] = meta["provider"]
    result["is_retracted"] = meta["is_retracted"]
    if meta["is_retracted"]:
        result["status"] = "retracted"
        result["reason"] = "Work is retracted"
    else:
        bib_title = bib_entry.get("title", "")
        bib_year = str(bib_entry.get("year", "")).strip()
        bib_author = _first_author_surname(bib_entry.get("author", ""))
        title_ok = (not bib_title) or _fuzzy_match(bib_title, str(meta["title"])) >= 0.70
        year_ok = (not bib_year) or (not meta["year"]) or (bib_year == meta["year"])
        author_ok = (not bib_author) or (not meta["first_author"]) or (bib_author == str(meta["first_author"]).lower())
        if title_ok and year_ok and author_ok:
            result["status"] = "verified"
            result["reason"] = "Metadata matched"
        else:
            result["status"] = "mismatch"
            result["reason"] = f"Metadata mismatch (title_ok={title_ok}, year_ok={year_ok}, author_ok={author_ok})"
    write(cache_file, result)
    return result


def verify_citations(root: Path, fetch_fn=fetch) -> tuple[list[str], list[str], dict]:
    failures: list[str] = []
    warnings: list[str] = []
    cited_keys = parse_tex_citations(root / "paper")
    bib_entries = parse_bib_entries(root / "paper/references.bib")
    ledger_path = root / "evidence/citation_ledger.json"
    ledger = read(ledger_path, expect=dict) if ledger_path.is_file() else {"references": []}
    refs = ledger.get("references", [])
    if not isinstance(refs, list):
        raise Blocked("evidence/citation_ledger.json: references must be a list")

    ledger_by_key = {str(r["key"]): r for r in refs if isinstance(r, dict) and r.get("key")}
    for k in sorted(cited_keys):
        if k not in bib_entries:
            failures.append(f"Cited key missing from references.bib: {k}")
        if k not in ledger_by_key:
            failures.append(f"Cited key missing from citation_ledger.json: {k}")
    for k in sorted(ledger_by_key):
        if k not in bib_entries:
            failures.append(f"citation_ledger.json key missing from references.bib: {k}")
    for k in sorted(bib_entries):
        if k not in cited_keys:
            warnings.append(f"Uncited BibTeX entry: {k}")

    cache_dir = root / "evidence/.verify_cache"
    verifications = []
    unverified_refs = 0
    for ref in refs:
        if not isinstance(ref, dict):
            continue
        key = ref.get("key", "")
        bib = bib_entries.get(key, {})
        doi = ref.get("doi") or bib.get("doi") or ""
        if doi:
            res = verify_doi_metadata(doi, bib, cache_dir, fetch_fn=fetch_fn)
            if res["is_retracted"]:
                failures.append(f"Retracted reference cited: {key} ({doi})")
            elif res["status"] != "verified":
                unverified_refs += 1
                failures.append(f"Citation DOI verification failed ({res['status']}): {key} ({res['reason']})")
            verifications.append({"key": key, **res})
        else:
            arxiv_id = ref.get("arxiv_id") or bib.get("eprint") or ""
            reason = ref.get("unresolvable_reason") or ""
            if arxiv_id or (isinstance(reason, str) and reason.strip()):
                verifications.append({
                    "key": key,
                    "status": "verified" if arxiv_id else "unresolvable_disclosed",
                    "arxiv_id": arxiv_id,
                    "unresolvable_reason": reason,
                    "checked_at": now(),
                })
            else:
                unverified_refs += 1
                failures.append(f"Reference {key} has no DOI, arxiv_id, or unresolvable_reason")
                verifications.append({"key": key, "status": "unverified", "checked_at": now()})

    summary = {"checked_at": now(), "references": verifications, "warnings": warnings, "unverified_references": unverified_refs}
    write(root / "evidence/citation_verification.json", summary)
    return failures, warnings, summary


def validate_result_manifest(root: Path, repo: Path) -> dict[str, dict]:
    path = root / "evidence/result_manifest.json"
    data = read(path, expect=dict)
    results = data.get("results")
    if not isinstance(results, list):
        raise Blocked("evidence/result_manifest.json: 'results' must be a list")
    by_id: dict[str, dict] = {}
    for item in results:
        if not isinstance(item, dict):
            raise Blocked("evidence/result_manifest.json: each result must be an object")
        rid = item.get("id")
        fpath = item.get("file")
        expected_sha = item.get("sha256")
        if not isinstance(rid, str) or not rid or not isinstance(fpath, str) or not fpath or not isinstance(expected_sha, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", expected_sha):
            raise Blocked(f"evidence/result_manifest.json: invalid result entry {item}")
        resolved = None
        for base in (root, repo):
            try:
                cand = inside(base, fpath)
                if cand.is_file():
                    resolved = cand
                    break
            except Blocked:
                continue
        if resolved is None:
            raise Blocked(f"result_manifest file not found in run or repo: {fpath}")
        if sha(resolved).lower() != expected_sha.lower():
            raise Blocked(f"result_manifest sha256 mismatch for {fpath}")
        by_id[rid] = item
        if isinstance(item.get("claim_id"), str) and item["claim_id"]:
            by_id[item["claim_id"]] = item
    return by_id


def validate_visual_checks(root: Path) -> list[str]:
    failures: list[str] = []
    vc_path = root / "evidence/visual_checks.json"
    data = read(vc_path, expect=dict)
    pages = data.get("pages")
    if not isinstance(pages, list):
        raise Blocked("evidence/visual_checks.json: 'pages' must be a list")
    checked_indices = set()
    for p in pages:
        if not isinstance(p, dict) or type(p.get("page")) is not int or p["page"] < 1 or p.get("status") not in {"pass", "fail"}:
            raise Blocked("evidence/visual_checks.json: invalid page entry")
        checked_indices.add(p["page"])
        if p["status"] == "fail":
            failures.append(f"visual_checks: page {p['page']} failed")
    pdf_path = root / "paper/main.pdf"
    if pdf_path.is_file():
        import pymupdf
        with pymupdf.open(pdf_path) as doc:
            expected = set(range(1, len(doc) + 1))
            missing = sorted(expected - checked_indices)
            if missing:
                failures.append(f"visual_checks missing pages: {missing}")
    return failures


def verify_cross_references_and_quotes(root: Path, config: dict) -> tuple[list[str], int]:
    failures: list[str] = []
    repo = Path(config["repo"])
    corpus = read(root / "literature/corpus.json", expect=dict).get("records", [])
    corpus_ids = {r.get("id") for r in corpus if isinstance(r, dict) and r.get("id")}
    claims_data = read(root / "evidence/claims.json", expect=dict)
    claims = claims_data.get("claims", [])
    if not isinstance(claims, list):
        raise Blocked("evidence/claims.json: 'claims' must be a list")
    claim_ids = {c.get("id") for c in claims if isinstance(c, dict) and c.get("id")}

    # Measured claims -> result_manifest.json
    manifest_map = {}
    if (root / "evidence/result_manifest.json").is_file():
        manifest_map = validate_result_manifest(root, repo)

    # Citation ledger claim_ids -> claims.json
    refs = read(root / "evidence/citation_ledger.json", expect=dict).get("references", [])
    for ref in refs:
        if not isinstance(ref, dict):
            continue
        for c in ref.get("claims", []):
            if isinstance(c, dict) and c.get("claim_id") and c["claim_id"] not in claim_ids:
                failures.append(f"citation_ledger references unknown claim_id: {c['claim_id']}")

    unverified_claims = 0
    quote_checks = []
    for c in claims:
        if not isinstance(c, dict):
            continue
        cid = c.get("id", "")
        kind = c.get("kind", "")
        if c.get("support") != "supported" and kind != "proposed":
            unverified_claims += 1
        ep = c.get("evidence_path")
        if ep:
            found_ep = False
            for base in (root, repo):
                try:
                    if inside(base, ep).is_file():
                        found_ep = True
                        break
                except Blocked:
                    continue
            if not found_ep:
                failures.append(f"Claim {cid} evidence_path missing: {ep}")
        if kind == "measured":
            if cid not in manifest_map and c.get("result_id") not in manifest_map:
                failures.append(f"Measured claim {cid} missing from result_manifest.json")
        elif kind == "literature":
            sid = c.get("source_id")
            if not sid or sid not in corpus_ids:
                failures.append(f"Literature claim {cid} source_id not in corpus.json: {sid}")
                continue
            loc = str(c.get("locator") or "")
            m_page = _PAGE_RE.search(loc)
            if not m_page:
                failures.append(f"Literature claim {cid} missing page number in locator: {loc!r}")
                continue
            page_num = int(m_page.group(1))
            lit_json_path = root / "literature/json" / f"{sid}.json"
            if lit_json_path.is_file():
                lit_doc = read(lit_json_path, expect=dict)
                page_count = lit_doc.get("page_count", 0)
                if page_num < 1 or page_num > page_count:
                    failures.append(f"Literature claim {cid} page {page_num} out of range (1..{page_count}) for {sid}")
                    continue
                # Quote / numeric spot-check
                if not c.get("paraphrase"):
                    pages_list = lit_doc.get("pages", [])
                    page_text = _norm(pages_list[page_num - 1].get("text", "")) if page_num <= len(pages_list) else ""
                    quote = c.get("quote") or ""
                    if not quote:
                        qm = _QUOTE_SPAN_RE.search(str(c.get("text") or ""))
                        if qm:
                            quote = qm.group(1)
                    if quote:
                        found = _norm(quote) in page_text
                        quote_checks.append({"claim_id": cid, "type": "quote", "found": found})
                        if not found:
                            failures.append(f"Quote spot-check failed for claim {cid} on page {page_num} of {sid}")
                    else:
                        nums = _NUMERIC_RE.findall(str(c.get("text") or ""))
                        if nums:
                            missing_nums = [n for n in nums if n not in page_text]
                            quote_checks.append({"claim_id": cid, "type": "numeric", "found": not missing_nums})
                            if missing_nums:
                                failures.append(f"Numeric spot-check failed for claim {cid} ({missing_nums}) on page {page_num} of {sid}")

    write(root / "evidence/claim_verification.json", {"checked_at": now(), "checks": quote_checks})
    return failures, unverified_claims


def verify_all(root: Path, config: dict, fetch_fn=fetch) -> list[str]:
    failures: list[str] = []
    cit_failures, _, cit_summary = verify_citations(root, fetch_fn=fetch_fn)
    failures.extend(cit_failures)
    failures.extend(validate_visual_checks(root))
    xref_failures, unverified_claims = verify_cross_references_and_quotes(root, config)
    failures.extend(xref_failures)

    # Engine-derived readiness comparison
    corpus = read(root / "literature/corpus.json", expect=dict).get("records", [])
    missing_extractions = sum(1 for r in corpus if isinstance(r, dict) and r.get("status") not in {"extracted", "abstract_only_accepted"})
    ready = read(root / "evidence/readiness.json", expect=dict)
    engine_counts = {
        "unverified_claims": unverified_claims,
        "unverified_references": cit_summary["unverified_references"],
        "missing_extractions": missing_extractions,
    }
    for k, v in engine_counts.items():
        if ready.get(k) != v:
            failures.append(f"readiness mismatch for {k}: agent={ready.get(k)}, engine={v}")
    return failures
