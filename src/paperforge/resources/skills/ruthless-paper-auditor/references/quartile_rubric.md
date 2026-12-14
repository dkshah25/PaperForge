# Quartile Rubric (Scopus/SJR or JCR style; fields differ, verify current rankings)

Quartile = rank of a journal within its subject category by impact (SJR/JIF). Q1 = top 25%, Q2 = next 25%, Q3 = next 25%, Q4 = bottom 25%. The PAPER is not a quartile; you judge which tier of journal it can realistically survive review at.

## Score each criterion 0–10 (be stingy). Then apply gates.

| Criterion | Weight |
|---|---|
| Novelty / conceptual advance | 20% |
| Technical soundness & rigor | 20% |
| Experimental breadth & statistical validity | 20% |
| Reproducibility (code, data, details) | 10% |
| Significance / impact / generality | 15% |
| Writing, structure, literature coverage | 10% |
| Ethics, limitations, integrity | 5% |

## Tier expectations

**Q1** — needs a clear, non-incremental advance; strong, recent baselines; multiple datasets/settings; ablations; variance + significance; theory or deep analysis; open, runnable code and data; limitations and failure analysis; polished writing and thorough, current literature. Typical weighted score ≥ 8.0.
**Q2** — solid contribution (moderate novelty OK), fair baselines, several datasets or one very strong benchmark, ablations, some statistical reporting, mostly reproducible. Score ≈ 6.5–7.9.
**Q3** — works and is correctly evaluated, but incremental, limited datasets, thinner baselines or analysis, adequate writing. Application/case-study papers fit here. Score ≈ 5.0–6.4.
**Q4 / regional / low-tier** — sound but narrow, small-scale, minimal novelty, or weak presentation. Score ≈ 4.0–4.9. Below 4.0 or any FATAL issue = **not publishable yet** at any reputable tier.

## Gates (override the score)
- Any FATAL issue (leakage, test-set tuning, irreproducible headline result, unsupported main claim) → cap at "not publishable until fixed". Do not assign a quartile; assign the tier reachable AFTER fixes.
- No code and no data availability → cap at Q3 for most fields (Q2 only if purely theoretical).
- Single dataset + no variance + no ablation → cap at Q3.
- Missing strong recent baselines → cap at Q2.
- No significance/novelty beyond incremental tweak → cap at Q3 even if clean.
- Paper-only or code-only audit → state that the verdict is provisional.
- Poor English/format alone is fixable; do not cap on it, but flag desk-reject risk.

## Output requirements
For each of Q1, Q2, Q3, Q4 give: Yes/No, the 2–4 rubric criteria that decide it, and what exactly is missing. Then:
1. Best realistic tier today.
2. Tier reachable after fixes + the concrete list of fixes and rough effort.
3. 3–6 candidate journals (scope match, article type, typical review time, APC/open-access, indexing). Verify current quartile via web search if available; otherwise label "verify on Scimago/JCR".
4. Acceptance likelihood (low/medium/high) with reasons.
5. Warn about predatory or mismatched venues; recommend checking Scimago, JCR, DOAJ, Think-Check-Submit.
