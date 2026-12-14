from __future__ import annotations
import gzip
import hashlib
import json
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from pathlib import Path
from .io import Blocked, read, write, sha, now, inside
from .network import fetch

MAX_PDF_PAGES = 200
MAX_PDF_BYTES = 80 * 1024 * 1024


def reconstruct_abstract(inv_index) -> str:
    if not isinstance(inv_index, dict) or not inv_index:
        return ""
    words: dict[int, str] = {}
    for token, positions in inv_index.items():
        if isinstance(positions, list):
            for pos in positions:
                if isinstance(pos, int):
                    words[pos] = str(token)
    if not words:
        return ""
    return " ".join(words[i] for i in sorted(words))


def _norm_title_author_year(record: dict) -> str:
    title = re.sub(r"\W+", "", (record.get("title") or "").lower())
    if not title:
        return ""
    authors = record.get("authors") or []
    first = ""
    if authors and isinstance(authors[0], str):
        first = re.sub(r"\W+", "", authors[0].split()[-1].lower()) if authors[0].split() else ""
    year = str(record.get("year") or "").strip()
    return f"{title}|{first}|{year}" if (first or year) else title


def identity(record):
    doi = (record.get("doi") or "").lower().strip()
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", doi)
    return doi or (record.get("arxiv_id") or "").split("v")[0] or _norm_title_author_year(record)


def merge(records, skipped=None):
    merged: dict[str, dict] = {}
    title_index: dict[str, str] = {}
    for record in records:
        if not isinstance(record, dict):
            if skipped is not None:
                skipped.append({"reason": "non-dict record"})
            continue
        doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", (record.get("doi") or "").lower().strip())
        arxiv_base = (record.get("arxiv_id") or "").split("v")[0].strip()
        tay = _norm_title_author_year(record)
        key = doi or arxiv_base or tay
        if not key:
            if skipped is not None:
                skipped.append({"title": record.get("title"), "reason": "missing identity"})
            continue
        match_reason = "doi" if doi else ("arxiv_id" if arxiv_base else "title_author_year")
        target_key = None
        if key in merged:
            target_key = key
        elif tay and tay in title_index:
            target_key = title_index[tay]
            match_reason = "cross_identity_title_author_year"
        if target_key is None:
            pid = "p_" + hashlib.sha256(key.encode()).hexdigest()[:16]
            entry = dict(record, id=pid, match_reason=match_reason, version_family=arxiv_base or doi or pid)
            merged[key] = entry
            if tay:
                title_index[tay] = key
        else:
            old = merged[target_key]
            if match_reason == "cross_identity_title_author_year":
                old["match_reason"] = match_reason
            old["pdf_urls"] = list(dict.fromkeys(old.get("pdf_urls", []) + record.get("pdf_urls", [])))
            old["discovered_by"] = list(dict.fromkeys(old.get("discovered_by", []) + record.get("discovered_by", [])))
            for field in ("abstract", "venue", "work_type", "publication_status", "citation_count", "language", "license", "doi", "arxiv_id"):
                if not old.get(field) and record.get(field):
                    old[field] = record[field]
            if record.get("is_retracted"):
                old["is_retracted"] = True
    return list(merged.values())

def openalex(query, pages, skipped=None):
    cursor = "*"
    rows, log = [], []
    headers = {}
    if os.environ.get("OPENALEX_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["OPENALEX_API_KEY"]
    mailto = os.environ.get("OPENALEX_MAILTO", "").strip()
    for page in range(pages):
        q_params = {"search": query, "per_page": 100, "cursor": cursor}
        if mailto:
            q_params["mailto"] = mailto
        params = urllib.parse.urlencode(q_params)
        url = "https://api.openalex.org/works?" + params
        raw = json.loads(fetch(url, headers=headers))
        log.append({"provider": "openalex", "query": query, "url": url, "retrieved_at": now(), "response": raw})
        for r in raw.get("results", []):
            if not isinstance(r, dict) or not r.get("id"):
                if skipped is not None:
                    skipped.append({"provider": "openalex", "reason": "missing id"})
                continue
            authorships = r.get("authorships", [])
            if not isinstance(authorships, list) or any(not isinstance(a, dict) or not isinstance(a.get("author"), dict) for a in authorships):
                if skipped is not None:
                    skipped.append({"provider": "openalex", "id": r.get("id"), "reason": "missing author block"})
                continue
            locations = r.get("locations") or []
            primary_loc = r.get("primary_location") or {}
            source_obj = (primary_loc.get("source") or {}) if isinstance(primary_loc, dict) else {}
            licenses = [l.get("license") for l in locations if isinstance(l, dict) and l.get("is_oa") and l.get("license")]
            rows.append({
                "title": r.get("title"),
                "doi": r.get("doi"),
                "year": r.get("publication_year"),
                "authors": [a["author"].get("display_name", "") for a in authorships],
                "abstract": reconstruct_abstract(r.get("abstract_inverted_index")),
                "venue": source_obj.get("display_name", "") if isinstance(source_obj, dict) else "",
                "work_type": r.get("type", ""),
                "publication_status": "retracted" if r.get("is_retracted") else ("preprint" if r.get("type") == "preprint" else "published"),
                "citation_count": r.get("cited_by_count", 0),
                "is_retracted": bool(r.get("is_retracted", False)),
                "language": r.get("language", ""),
                "license": licenses[0] if licenses else "",
                "source_url": r["id"],
                "pdf_urls": list(dict.fromkeys(l["pdf_url"] for l in locations if isinstance(l, dict) and l.get("pdf_url") and l.get("is_oa"))),
                "licenses": licenses,
                "discovered_by": ["openalex"],
                "raw_id": r["id"],
            })
        cursor = raw.get("meta", {}).get("next_cursor")
        if not cursor or not raw.get("results"):
            break
    return rows, log

def arxiv(query, pages):
    ns = {"a": "http://www.w3.org/2005/Atom"}
    rows, logs = [], []
    for page in range(pages):
        url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode({"search_query": "all:" + query, "start": page * 50, "max_results": 50})
        data = fetch(url)
        feed = ET.fromstring(data)
        logs.append({"provider": "arxiv", "query": query, "url": url, "retrieved_at": now(), "response_xml": data.decode()})
        entries = feed.findall("a:entry", ns)
        for r in entries:
            source = r.findtext("a:id", namespaces=ns)
            rows.append({"title": " ".join(r.findtext("a:title", default="", namespaces=ns).split()),
                         "abstract": " ".join(r.findtext("a:summary", default="", namespaces=ns).split()),
                         "arxiv_id": source.rsplit("/", 1)[-1], "source_url": source,
                         "authors": [a.findtext("a:name", namespaces=ns) for a in r.findall("a:author", ns)],
                         "year": r.findtext("a:published", default="", namespaces=ns)[:4],
                         "venue": "arXiv", "work_type": "preprint", "is_retracted": False,
                         "pdf_urls": [l.attrib["href"].replace("http:", "https:", 1) for l in r.findall("a:link", ns) if l.attrib.get("title") == "pdf"],
                         "discovered_by": ["arxiv"], "publication_status": "preprint"})
        if len(entries) < 50:
            break
        if page + 1 < pages:
            import time
            time.sleep(3)
    return rows, logs

def discover(root, config):
    plan = read(root / "protocol.json")
    queries = plan.get("queries", [])
    if not queries or not all(isinstance(q, str) and q.strip() for q in queries):
        raise Blocked("protocol.json requires a nonempty queries array")
    rows, logs, failures, skipped = [], [], [], []
    for provider in config["providers"]:
        adapter = {"openalex": openalex, "arxiv": arxiv}[provider]
        for query in queries:
            try:
                if provider == "openalex":
                    r, log = adapter(query, config["pages_per_query"], skipped=skipped)
                else:
                    r, log = adapter(query, config["pages_per_query"])
                rows.extend(r); logs.extend(log)
            except (Blocked, ValueError, ET.ParseError) as exc:
                failures.append({"provider": provider, "query": query, "error": str(exc)})
    # Agent-supplied records support domain databases, citation chasing and local corpora.
    if (root / "literature/additional.json").exists():
        rows.extend(read(root / "literature/additional.json"))
    merged = merge(rows, skipped=skipped)
    write(root / "literature/search_log.json", {"queries": logs, "failures": failures, "skipped": skipped,
          "limits": {"pages_per_query": config["pages_per_query"], "exhaustive": False}})
    if not merged:
        raise Blocked("No literature retrieved; configure access or supply literature/additional.json")
    write(root / "literature/candidates.json", merged)

def prepare_screening_batches(root: Path, config: dict) -> list[Path]:
    """Pre-rank candidates by query-term overlap, citation count, recency; cap and write batches."""
    candidates = read(root / "literature/candidates.json", expect=list)
    plan = read(root / "protocol.json", expect=dict)
    terms = {w for q in plan.get("queries", []) if isinstance(q, str) for w in re.findall(r"[a-z0-9]+", q.lower()) if len(w) > 2}

    def _score(c: dict) -> tuple:
        text = f"{c.get('title', '')} {c.get('abstract', '')}".lower()
        overlap = sum(1 for t in terms if t in text)
        cites = int(c.get("citation_count") or 0)
        year = int(str(c.get("year") or "0")[:4] or 0)
        return (overlap, cites, year)

    ranked = sorted(candidates, key=_score, reverse=True)
    cap = int(config.get("max_candidates", 600))
    discarded = max(0, len(ranked) - cap)
    kept = ranked[:cap]
    batch_size = int(config.get("screening_batch_size", 60))
    batch_dir = root / "literature/screening_batches"
    batch_dir.mkdir(parents=True, exist_ok=True)
    batch_paths: list[Path] = []
    for idx in range(0, max(1, len(kept)), batch_size):
        chunk = kept[idx:idx + batch_size]
        bpath = batch_dir / f"{(idx // batch_size) + 1:03}.json"
        write(bpath, [
            {
                "id": c.get("id"),
                "title": c.get("title"),
                "abstract": c.get("abstract", ""),
                "year": c.get("year"),
                "venue": c.get("venue", ""),
                "citation_count": c.get("citation_count", 0),
                "doi": c.get("doi", ""),
                "arxiv_id": c.get("arxiv_id", ""),
            }
            for c in chunk
        ])
        batch_paths.append(bpath)
    write(root / "literature/screening_meta.json", {
        "total_candidates": len(candidates),
        "cap": cap,
        "discarded_count": discarded,
        "batch_size": batch_size,
        "batch_count": len(batch_paths),
    })
    return batch_paths


def extract(pdf, output, paper_id, ocr=False, max_pages=MAX_PDF_PAGES, max_bytes=MAX_PDF_BYTES):
    import pymupdf
    pdf_path = Path(pdf)
    if pdf_path.stat().st_size > max_bytes:
        raise Blocked(f"PDF exceeds max_bytes ({max_bytes}): {pdf_path.name}")
    pages, warnings, md_lines = [], [], [f"# {paper_id}", ""]
    render_dir = output.parent / (paper_id + "_pages")
    render_dir.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(pdf_path) as doc:
        if doc.needs_pass or not len(doc):
            raise Blocked("Encrypted or empty PDF")
        if len(doc) > max_pages:
            warnings.append(f"PDF has {len(doc)} pages (limit {max_pages}); truncated to {max_pages}")
        for i, page in enumerate(doc):
            if i >= max_pages:
                break
            tp = None
            text = page.get_text("text", sort=True)
            if len(text.strip()) < 40:
                if ocr:
                    try:
                        tp = page.get_textpage_ocr(dpi=300, full=True)
                        text = page.get_text("text", textpage=tp, sort=True)
                    except Exception as exc:
                        warnings.append(f"Page {i + 1}: OCR failed ({type(exc).__name__})")
                if len(text.strip()) < 40:
                    warnings.append(f"Page {i + 1}: sparse text; visual reconciliation required")
            blocks = page.get_text("dict", textpage=tp, sort=True)["blocks"]
            # Preserve text geometry; image bytes are represented by page renders.
            for block in blocks:
                block.pop("image", None); block.pop("mask", None)
            image = render_dir / f"page_{i + 1:04}.png"
            page.get_pixmap(dpi=120).save(image)
            pages.append({"page": i + 1, "width": page.rect.width, "height": page.rect.height,
                          "text": text, "blocks": blocks, "render": image.name, "ocr_used": tp is not None})
            md_lines.append(f"## Page {i + 1}")
            if "table" in text.lower():
                md_lines.append("[TABLE DETECTED - verify against render]")
            md_lines.append(text.strip())
            md_lines.append("")
    value = {"schema_version": "1.0", "paper_id": paper_id, "pdf_sha256": sha(pdf_path),
             "parser": {"name": "PyMuPDF", "version": pymupdf.VersionBind},
             "page_count": len(pages), "pages": pages, "warnings": warnings,
             "quality": "needs_semantic_review", "sections": [], "tables": [], "figures": [],
             "equations": [], "references": [], "footnotes": [], "supplements": []}
    write(output, value)
    # Also write gzip-compressed JSON alongside for compact storage
    gz_path = output.with_suffix(output.suffix + ".gz")
    with gzip.open(gz_path, "wt", encoding="utf-8") as gf:
        json.dump(value, gf, ensure_ascii=False)
    # Emit compact Markdown for agents
    text_dir = output.parent.parent / "text"
    text_dir.mkdir(parents=True, exist_ok=True)
    (text_dir / f"{paper_id}.md").write_text("\n".join(md_lines), encoding="utf-8")
    return value


def unpaywall_lookup(doi: str, email: str, fetch_fn=fetch) -> list[str]:
    clean_doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", (doi or "").strip(), flags=re.I)
    if not clean_doi or not email:
        return []
    url = f"https://api.unpaywall.org/v2/{urllib.parse.quote(clean_doi, safe='/')}?{urllib.parse.urlencode({'email': email})}"
    try:
        raw = json.loads(fetch_fn(url))
        urls = []
        best = raw.get("best_oa_location") or {}
        if isinstance(best, dict) and best.get("url_for_pdf"):
            urls.append(best["url_for_pdf"])
        for loc in raw.get("oa_locations") or []:
            if isinstance(loc, dict) and loc.get("url_for_pdf"):
                urls.append(loc["url_for_pdf"])
        return list(dict.fromkeys(urls))
    except Exception:
        return []

def ingest(root, config, unresolved_only=False):
    candidates = read(root / "literature/candidates.json")
    selection = read(root / "literature/selection.json")
    decisions = selection.get("decisions", [])
    ids = [d.get("id") for d in decisions]
    if len(ids) != len(set(ids)) or set(ids) != {p["id"] for p in candidates}:
        raise Blocked("Screening must decide every candidate exactly once")
    decision_map = {}
    for d in decisions:
        if d.get("decision") not in {"include", "exclude"} or not d.get("reason"):
            raise Blocked("Each screening decision needs include/exclude and a reason")
        if d.get("full_text_status") == "abstract_only_accepted":
            if d.get("decision") != "include":
                raise Blocked("full_text_status='abstract_only_accepted' is only valid for included records")
            if config.get("paper_type") == "research":
                raise Blocked("full_text_status='abstract_only_accepted' is not allowed for research paper_type")
            if not isinstance(d.get("full_text_reason"), str) or not d["full_text_reason"].strip():
                raise Blocked("full_text_status='abstract_only_accepted' requires a non-empty full_text_reason")
        decision_map[d["id"]] = d
    included = {d["id"] for d in decisions if d["decision"] == "include"}
    if not included:
        raise Blocked("No included literature")
    existing_map = {}
    corpus_path = root / "literature/corpus.json"
    if unresolved_only and corpus_path.exists():
        for rec in read(corpus_path).get("records", []):
            existing_map[rec.get("id")] = rec
    results = []
    for paper in candidates:
        if paper["id"] not in included:
            continue
        pid = paper["id"]
        if not isinstance(pid, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,80}", pid):
            raise Blocked("Invalid paper ID; only letters, numbers, underscores and hyphens are allowed")
        if unresolved_only and pid in existing_map and existing_map[pid].get("status") == "extracted":
            prev = existing_map[pid]
            if (root / prev.get("pdf", "")).is_file() and (root / prev.get("json", "")).is_file():
                results.append(prev)
                continue
        d = decision_map[pid]
        if d.get("full_text_status") == "abstract_only_accepted":
            results.append({
                "id": pid,
                "title": paper["title"],
                "status": "abstract_only_accepted",
                "full_text_reason": d["full_text_reason"].strip(),
                "errors": [],
            })
            continue
        pdf = root / "literature/pdfs" / (pid + ".pdf")
        output = root / "literature/json" / (pid + ".json")
        pdf.parent.mkdir(parents=True, exist_ok=True)
        output.parent.mkdir(parents=True, exist_ok=True)
        record = {"id": pid, "title": paper["title"], "status": "unavailable", "errors": []}
        if not pdf.exists():
            urls = list(paper.get("pdf_urls", []))
            unpaywall_email = os.environ.get("UNPAYWALL_EMAIL", "").strip()
            if not urls and unpaywall_email and paper.get("doi"):
                urls = unpaywall_lookup(paper["doi"], unpaywall_email)
            for url in urls:
                try:
                    data = fetch(url)
                    if b"%PDF-" not in data[:1024]:
                        raise Blocked("Response is not a PDF")
                    temp = pdf.with_suffix(".part")
                    temp.write_bytes(data); temp.replace(pdf)
                    record["download_url"] = url
                    break
                except (Blocked, OSError) as exc:
                    record["errors"].append(str(exc))
        if pdf.exists():
            try:
                if not output.exists() or read(output).get("pdf_sha256") != sha(pdf):
                    extract(pdf, output, pid, config["ocr"])
                record.update(status="extracted", pdf=str(pdf.relative_to(root)), json=str(output.relative_to(root)), sha256=sha(pdf))
            except Exception as exc:
                record.update(status="parse_failed")
                record["errors"].append(f"{type(exc).__name__}: {exc}")
        results.append(record)
    write(corpus_path, {"records": results, "created_at": now()})
    unresolved = [r for r in results if r["status"] not in {"extracted", "abstract_only_accepted"}]
    if unresolved:
        details = "; ".join(
            f"{r['id']} ({r.get('title', '')}): errors={r.get('errors', [])}, expected=literature/pdfs/{r['id']}.pdf"
            for r in unresolved
        )
        raise Blocked(
            f"Incomplete full-text ingestion ({len(unresolved)} unresolved): {details}. "
            "Supply lawful PDFs at the expected paths and run `paperforge retry-ingest`."
        )
