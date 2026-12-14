# Paper Audit Checklist (go through ALL; cite section/page/table)

## 1. Novelty & contribution
- State in one sentence what is actually new. Is it incremental (swap a module, new dataset of same task, combine A+B)?
- Compare against the closest 5–10 prior works; is the delta real and non-obvious?
- Are contribution bullets over-claimed relative to evidence?

## 2. Related work
- Missing key/recent works (last 2–3 years), missing the true SOTA, missing classical baselines.
- Self-serving or strawman framing; unfair characterization of prior work.
- Citations: wrong, missing, excessive self-citation, unverifiable, preprint-only support for key claims.

## 3. Problem formulation & motivation
- Is the problem well-defined, important, and justified with evidence (not just assertion)?
- Assumptions explicit and realistic? Notation consistent?

## 4. Methodology & math
- Every equation: derivation correct, dimensions consistent, symbols defined once.
- Hidden assumptions, unproven theorems, hand-wavy proofs, convergence/complexity claims without proof.
- Design choices justified or just asserted? Hyperparameters explained?

## 5. Datasets
- Size, balance, source, collection protocol, labeling quality, inter-annotator agreement, licensing, bias, representativeness.
- Is dataset too small/easy/saturated to support the claim? Single dataset only = generalization claim unsupported.

## 6. Experiments
- Baselines: strong, recent, fairly tuned, same protocol. Missing obvious ones.
- Metrics appropriate and complete (not just accuracy); sanity checks (random/majority baselines).
- Ablations: every component isolated; interactions.
- Variance: seeds, std, confidence intervals, significance tests. Differences within noise?
- Generalization: out-of-distribution, cross-dataset, robustness, failure cases.
- Efficiency claims backed by measurements; hardware reported.
- Cherry-picked qualitative examples? Error analysis present?

## 7. Claims vs. evidence
- List every claim; mark SUPPORTED / PARTIAL / UNSUPPORTED. Words like "significantly", "state-of-the-art", "robust", "novel", "first" need proof.
- Causal language from correlational evidence. Interpretability claims without validation.

## 8. Limitations, ethics, impact
- Honest limitations section? Failure modes? Societal risk, bias, dual use, privacy, consent/IRB.

## 9. Writing & presentation
- Abstract matches results. Logical flow. Jargon, grammar, length, redundancy.
- Figures/tables: readable, labeled, axes/units, error bars, consistent with text; numbers identical across abstract/text/tables.
- Template/format compliance, reference formatting, supplementary completeness.

## 10. Integrity checks
- Plagiarism/self-plagiarism risk, duplicated figures, text from prior work, AI-generated filler, fabricated or non-existent citations (verify suspicious references).
- Data/code availability statement truthful.
