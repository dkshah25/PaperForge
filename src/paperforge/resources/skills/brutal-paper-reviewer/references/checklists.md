# Paper-Type Checklists

Contents: ML/empirical · Theory · Clinical/medical · Social science · Systems · Survey/review · Red-flag phrases

## Empirical ML / AI
- Test-set contamination or tuning on test set? Pretraining data overlap with benchmark?
- Baselines re-run with equal tuning budget, or copied from old papers with different setups?
- Number of seeds; variance reported; are gains within seed noise?
- Compute, parameters, data, and wall-clock matched across methods?
- Ablation isolates each claimed component? Any component that does nothing?
- Benchmark saturated, gamed, or chosen post hoc? Only favorable datasets reported?
- Hyperparameters in appendix: were they searched only for the proposed method?
- "Emergent", "understands", "reasons" claims backed by controls against shortcut/memorization explanations?
- LLM-as-judge: judge bias, self-preference, no human validation?
- Failure cases shown or hidden? Qualitative examples cherry-picked?
- Scaling claims extrapolated beyond tested range?

## Theory
- Every assumption listed; are they realistic or conveniently vacuous?
- Does the theorem apply to the algorithm actually run in experiments?
- Bounds vacuous at practical parameter values? Constants hidden in O()?
- Proof gaps, circular steps, undefined quantities, unjustified exchange of limits?
- Is the result new or a corollary of a known theorem?
- Lower bounds or tightness shown?

## Clinical / Medical
- Randomization, allocation concealment, blinding; intention-to-treat vs per-protocol.
- Pre-registration; outcome switching; primary vs secondary endpoints.
- Sample size/power calculation; attrition and missing data handling.
- Surrogate endpoints presented as clinical outcomes.
- Absolute vs relative risk reporting; NNT; confidence intervals.
- Population representativeness; exclusion criteria; generalizability.
- Conflicts of interest and funding; ethics approval/IRB.
- Subgroup fishing; multiple comparisons.

## Social science / Observational
- Causal identification strategy: what makes the effect causal? Confounders, reverse causation, collider bias.
- Measurement validity and reliability; construct vs operationalization.
- Sample: WEIRD, convenience, MTurk, self-selection; response rates.
- Researcher degrees of freedom; forking paths; pre-registration.
- Effect sizes vs p-values; robustness checks; replication.
- Survey wording, demand effects, social desirability.

## Systems / Engineering
- Workloads realistic or synthetic and favorable? Scale tested vs scale claimed.
- Baselines properly configured? Hardware, versions, warm-up, caching controlled?
- Tail latency, variance, and failure modes reported, not just averages.
- Overhead, cost, and complexity of deployment ignored?
- Artifact available and runnable?

## Survey / Review
- Search protocol and inclusion criteria stated? Selection bias?
- Taxonomy meaningful or just a list? Any real synthesis or open problems identified?
- Misattributions, outdated coverage, citation-padding.

## Red-flag phrases (investigate each)
- "To the best of our knowledge, we are the first" → verify with search.
- "Significantly outperforms" → where is the test and the error bar?
- "Extensive experiments" → how many datasets/seeds really?
- "We leave X to future work" → is X the hard part that makes the claim valid?
- "Without loss of generality" → is there loss of generality?
- "As is well known" / "it is obvious that" → unproven assertion.
- "Our method is robust" → to what, measured how?
- Abstract numbers that don't match the results table.
