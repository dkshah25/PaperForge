# Citation Failure Modes: Detection Catalogue

Contents: A. Existence failures · B. Metadata failures · C. Claim failures · D. Integrity failures · E. Structural failures · F. Red flags for AI-generated text

## A. Existence failures

| Pattern | How to detect |
|---|---|
| **Fully fabricated reference** | Exact-title search returns nothing; DOI absent or dead; authors never co-published. Try title in quotes, then 6-8 distinctive title words, then first author + year + venue. |
| **Frankenstein reference** | Real authors + real venue + invented title; or real title + wrong authors. Check the author's publication list for that year. |
| **Blended title** | Title merges two real papers. Search each half separately. |
| **Phantom venue / volume** | The volume, issue, or page range does not exist in that journal. Check the journal's issue archive. |
| **DOI mismatch** | DOI resolves to a different paper. Always open `https://doi.org/<DOI>` and compare title and authors. |
| **Dead URL, no archive** | Web source unreachable. Check the Wayback Machine via search results. If neither works, report as unverifiable. |
| **Nonexistent book edition / ISBN** | Check the publisher's page or a library catalogue record. |

## B. Metadata failures

- Wrong year (online-first vs. issue year; conference year vs. proceedings year)
- Author order swapped, author dropped, initials wrong, diacritics stripped, name changed after marriage/transliteration
- Journal name abbreviated incorrectly or conflated with a sister journal (e.g., main journal vs. its "Letters" or "Communications" companion)
- Page range copied from the wrong article in the same issue
- Article number vs. page range confusion in online-only journals
- Conference paper cited as journal article, or vice versa
- Arxiv version cited with the wrong version number or year
- Editor vs. author confusion for edited volumes
- Title in a translated or original language inconsistently

## C. Claim failures

| Pattern | Test |
|---|---|
| **Unsupported claim** | Find the sentence in the source that makes the claim. If you cannot, it is `NOT FOUND IN SOURCE`. |
| **Reversed finding** | Source reports no effect or opposite direction. Read results, not the intro. |
| **Correlation -> causation** | Source says "associated with"; paper says "causes". |
| **Scope inflation** | Source studied mice / one country / one cohort; paper generalizes to humans / everywhere. |
| **Hedge stripping** | "may", "suggests", "in some cases" turned into flat assertion. |
| **Number drift** | A percentage, n, p-value, or effect size differs from the source. Check table and abstract. |
| **Introduction citation** | Paper cites a source's *literature review* statement as if it were that source's own finding. This is citation laundering. |
| **Cherry-picking** | Source has a main conclusion opposite to the use the paper makes of one sub-result. |
| **Misquote** | Quoted wording not found, altered, or taken out of context. Verify the page. |
| **Wrong source for true claim** | Claim is accurate but the cited paper is not where it comes from. |
| **Citation bracket dump** | `[4-11]` attached to a specific claim. Test several individually; at least some will not support it. |
| **Zombie citation** | A claim kept alive by citation chains that bottom out in one weak or unverifiable source. Trace the chain. |

## D. Integrity failures

- Retracted paper cited as valid evidence (check Crossref update-type metadata, publisher page, PubMed retraction notice, Retraction Watch Database)
- Corrected paper where the correction changes the cited result
- Expression of concern not acknowledged
- Paper from a predatory or hijacked journal (cloned journal site; check the real journal's official domain)
- Preprint cited as peer-reviewed
- Secondary source cited as if the original were read
- Self-plagiarized or duplicated publication presented as independent corroboration
- Withdrawn dataset or superseded guideline cited as current

## E. Structural failures

- In-text citation with no list entry; list entry with no in-text citation
- Numbered citation points to the wrong entry after a late edit (off-by-one drift is the classic sign: every citation after a certain point is off by one)
- Numbering order not by first appearance (where required)
- Two different works collapsed to the same author-year label with no a/b/c disambiguation
- The same work listed twice under different spellings
- Citation appears in figure/table captions or supplementary text but not the reference list
- Reference list includes works only cited in the abstract or acknowledgments with no body usage
- Personal communications or unpublished data placed in the reference list where the style says in-text only

## F. Red flags specific to AI-generated or AI-assisted text

Treat any paper with several of these as presumptively contaminated and audit with maximum suspicion:

1. References that are suspiciously on-topic, with perfect-fit titles for each claim.
2. Plausible-but-generic author names with common surnames and no verifiable footprint.
3. DOIs that are correct in shape (`10.xxxx/...`) but fail to resolve or resolve elsewhere.
4. Round or patterned page ranges and volume numbers.
5. Journal names that are real but slightly off (a real journal never publishing under that exact title).
6. Citation years clustered right at the model's training horizon, with nothing recent.
7. Authoritative-sounding statistics attributed to a source that does not contain them.
8. A reference list where nearly every entry "checks out" on a quick glance but fails on exact-title search.
9. Real papers cited for claims they never make (the subtler and more common failure).
10. Reference lists that are internally consistent in formatting to an unnatural degree while the metadata is wrong.

The correct response to any of these is the same: verify against a retrieved record, one reference at a time.
