#!/usr/bin/env python3
"""Mechanical citation extractor and cross-checker (Phase 1 of citation-inquisitor).

Usage:
    python extract_citations.py paper.txt [--out audit_structure.json]

Finds in-text citations (numeric and author-year), parses the reference list,
cross-matches the two, and reports structural problems. Output is a LEAD LIST:
a human/Claude must still read the paper. Nothing here verifies that a source
exists or supports a claim.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict

HEADING_RE = re.compile(
    r"^\s*(references|reference list|bibliography|works cited|literature cited)\s*$",
    re.IGNORECASE | re.MULTILINE,
)
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s\"<>]+", re.IGNORECASE)
YEAR_RE = re.compile(r"\b(1[5-9]\d{2}|20\d{2})([a-z])?\b")


def split_body_and_refs(text):
    matches = list(HEADING_RE.finditer(text))
    if not matches:
        return text, ""
    m = matches[-1]  # last heading is almost always the real list
    return text[: m.start()], text[m.end():]


def expand_numeric(token):
    """'1,3-5' -> [1,3,4,5]"""
    nums = []
    for part in re.split(r"\s*,\s*", token.strip()):
        part = part.replace("\u2013", "-").replace("\u2014", "-")
        if "-" in part:
            a, _, b = part.partition("-")
            if a.strip().isdigit() and b.strip().isdigit():
                lo, hi = int(a), int(b)
                if 0 < hi - lo < 200:
                    nums.extend(range(lo, hi + 1))
                    continue
        if part.strip().isdigit():
            nums.append(int(part))
    return nums


NUMERIC_RE = re.compile(r"\[(\d+(?:\s*[,\u2013\u2014-]\s*\d+)*)\]")
AUTHOR_YEAR_RE = re.compile(
    r"\(([^()]*?\b(?:1[5-9]\d{2}|20\d{2})[a-z]?\b[^()]*?)\)"
)
NARRATIVE_RE = re.compile(
    r"\b([A-Z][A-Za-z'\u2019\-]+(?: (?:and|&) [A-Z][A-Za-z'\u2019\-]+| et al\.?)?)\s*\(((?:1[5-9]\d{2}|20\d{2})[a-z]?)\)"
)


def find_in_text(body):
    numeric = defaultdict(list)  # number -> [positions]
    order_seen = []
    for m in NUMERIC_RE.finditer(body):
        for n in expand_numeric(m.group(1)):
            numeric[n].append(m.start())
            if n not in order_seen:
                order_seen.append(n)

    author_year = []
    for m in AUTHOR_YEAR_RE.finditer(body):
        inner = m.group(1)
        for chunk in re.split(r";", inner):
            ym = YEAR_RE.search(chunk)
            am = re.match(r"\s*(?:e\.g\.,?|see|cf\.|also)?\s*([A-Z][A-Za-z'\u2019\-]+)", chunk)
            if ym and am:
                author_year.append(
                    {"surname": am.group(1), "year": ym.group(1) + (ym.group(2) or ""),
                     "raw": chunk.strip(), "pos": m.start()}
                )
    for m in NARRATIVE_RE.finditer(body):
        surname = m.group(1).split()[0]
        author_year.append(
            {"surname": surname, "year": m.group(2), "raw": m.group(0), "pos": m.start()}
        )
    return numeric, order_seen, author_year


def split_references(ref_text):
    ref_text = ref_text.strip()
    if not ref_text:
        return []
    # numbered: "[1] ..." or "1. ..." at line start
    numbered = re.split(r"\n\s*(?=\[\d+\]|\d{1,3}\.\s)", "\n" + ref_text)
    numbered = [x.strip() for x in numbered if x.strip()]
    if len(numbered) >= 3 and all(re.match(r"^(\[\d+\]|\d{1,3}\.\s)", x) for x in numbered[:3]):
        return numbered
    # otherwise one entry per blank-line-separated block, else per line starting with a capital surname
    blocks = [b.strip().replace("\n", " ") for b in re.split(r"\n\s*\n", ref_text) if b.strip()]
    if len(blocks) >= 3:
        return blocks
    lines = [l.strip() for l in ref_text.split("\n") if l.strip()]
    entries, cur = [], ""
    for l in lines:
        if re.match(r"^[A-Z][A-Za-z'\u2019\-]+,\s", l) and cur:
            entries.append(cur)
            cur = l
        else:
            cur = (cur + " " + l).strip()
    if cur:
        entries.append(cur)
    return entries


def parse_entry(entry, idx):
    num_m = re.match(r"^\[?(\d{1,3})[\].]\s*", entry)
    number = int(num_m.group(1)) if num_m else None
    body = entry[num_m.end():] if num_m else entry
    ym = YEAR_RE.search(body)
    sm = re.match(r"\s*([A-Z][A-Za-z'\u2019\-]+)", body)
    doi = DOI_RE.search(entry)
    return {
        "index": idx,
        "number": number,
        "first_surname": sm.group(1) if sm else None,
        "year": (ym.group(1) + (ym.group(2) or "")) if ym else None,
        "doi": doi.group(0).rstrip(".,;)") if doi else None,
        "has_url": bool(re.search(r"https?://", entry)),
        "raw": entry,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    with open(args.path, encoding="utf-8", errors="replace") as f:
        text = f.read()

    body, ref_text = split_body_and_refs(text)
    entries = [parse_entry(e, i + 1) for i, e in enumerate(split_references(ref_text))]
    numeric, order_seen, author_year = find_in_text(body)

    problems = []
    if not ref_text.strip():
        problems.append({"severity": "MAJOR", "issue": "No reference-list heading found. Locate the list manually."})

    # numeric style
    if numeric:
        ref_numbers = {e["number"] for e in entries if e["number"] is not None}
        if not ref_numbers:
            ref_numbers = {e["index"] for e in entries}
        for n in sorted(numeric):
            if n not in ref_numbers:
                problems.append({"severity": "MAJOR", "issue": f"Orphan citation: [{n}] cited in text but absent from the reference list."})
        for n in sorted(ref_numbers):
            if n not in numeric:
                problems.append({"severity": "MODERATE", "issue": f"Orphan reference: entry {n} never cited in the text."})
        if order_seen != sorted(order_seen, key=lambda x: x):
            first_seen_sorted = sorted(set(order_seen))
            expected = list(range(1, len(first_seen_sorted) + 1))
            if order_seen != expected:
                problems.append({"severity": "MODERATE", "issue": "Numbers do not first appear in ascending order (matters for IEEE/Vancouver). First-appearance order: " + ", ".join(map(str, order_seen[:40]))})
        gaps = [n for n in range(1, max(ref_numbers) + 1) if n not in ref_numbers] if ref_numbers else []
        if gaps:
            problems.append({"severity": "MAJOR", "issue": f"Gaps in reference numbering: missing {gaps[:20]}"})

    # author-year style
    if author_year:
        list_keys = {}
        for e in entries:
            if e["first_surname"] and e["year"]:
                list_keys.setdefault((e["first_surname"].lower(), e["year"][:4]), []).append(e)
        cited_keys = Counter((c["surname"].lower(), c["year"][:4]) for c in author_year)
        for (s, y), cnt in sorted(cited_keys.items()):
            if (s, y) not in list_keys:
                problems.append({"severity": "MAJOR", "issue": f"Orphan citation: {s.title()} {y} cited {cnt}x, no matching list entry (check year/spelling)."})
        for (s, y), es in sorted(list_keys.items()):
            if (s, y) not in cited_keys:
                problems.append({"severity": "MODERATE", "issue": f"Orphan reference: {s.title()} {y} listed but not cited in text."})
            if len(es) > 1 and not all(e["year"] and e["year"][-1].isalpha() for e in es):
                problems.append({"severity": "MODERATE", "issue": f"{s.title()} {y}: {len(es)} entries without a/b/c disambiguation."})

    if not numeric and not author_year:
        problems.append({"severity": "MAJOR", "issue": "No in-text citations detected. Style may be footnote-based or unusual; read manually."})

    # duplicates
    seen = {}
    for e in entries:
        key = e["doi"].lower() if e["doi"] else re.sub(r"\W+", "", e["raw"].lower())[:80]
        if key in seen:
            problems.append({"severity": "MODERATE", "issue": f"Possible duplicate entries: {seen[key]} and {e['index']}."})
        else:
            seen[key] = e["index"]

    # per-entry red flags
    for e in entries:
        if not e["year"]:
            problems.append({"severity": "MAJOR", "issue": f"Entry {e['index']}: no year detected."})
        if not e["doi"] and not e["has_url"]:
            problems.append({"severity": "MINOR", "issue": f"Entry {e['index']}: no DOI or URL (verify by title search)."})
        if re.search(r"\{.*?\}|\[\?\]|ZOTERO|MENDELEY|EN\.CITE|\bUnknown\b", e["raw"]):
            problems.append({"severity": "MAJOR", "issue": f"Entry {e['index']}: reference-manager artifact or placeholder text."})
        if e["doi"] and not re.match(r"^10\.\d{4,9}/\S+$", e["doi"]):
            problems.append({"severity": "MAJOR", "issue": f"Entry {e['index']}: malformed DOI '{e['doi']}'."})

    result = {
        "counts": {
            "in_text_numeric_distinct": len(numeric),
            "in_text_author_year_mentions": len(author_year),
            "reference_entries": len(entries),
            "entries_with_doi": sum(1 for e in entries if e["doi"]),
        },
        "problems": problems,
        "entries": entries,
        "note": "Lead list only. Existence, metadata, and claim support must be verified against retrieved sources.",
    }

    out = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(out)
        print(f"Wrote {args.out}")
    print(json.dumps(result["counts"], indent=2))
    for p in problems:
        print(f"[{p['severity']}] {p['issue']}")
    if not args.out:
        print(out)


if __name__ == "__main__":
    sys.exit(main())
