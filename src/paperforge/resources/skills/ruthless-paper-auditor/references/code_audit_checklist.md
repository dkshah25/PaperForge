# Code Audit Checklist (go through ALL; cite file:line)

## A. Correctness
- Does each function do what its name/docstring/paper says? Off-by-one, wrong axis, wrong broadcasting, wrong loss sign, wrong normalization, silent dtype casts.
- Metric implementations: hand-verify on a tiny example. Averaging (macro/micro/weighted), threshold choice, ignored classes, NaN handling.
- Dead code, unused flags, commented-out experiments that hint at cherry-picking.
- Equation-to-code fidelity: every paper equation mapped to its implementation.

## B. Data leakage & evaluation validity (highest priority)
- Train/val/test split done BEFORE preprocessing, scaling, feature selection, augmentation, oversampling, tokenizer/vocab building, imputation.
- Duplicates / near-duplicates / same-patient / same-subject / same-source across splits; temporal leakage; label leakage in features or filenames.
- Hyperparameters or early stopping tuned on the test set; "best epoch on test".
- Test set touched more than once; model selection on test.
- Pretrained model contamination (benchmarks seen in pretraining).
- Cross-validation done properly (nested where tuning); stratification and grouping.

## C. Reproducibility
- Seeds set for python/numpy/torch/CUDA/dataloader workers; determinism flags.
- Pinned dependencies (versions, lockfile, Docker/conda env). Does install actually work?
- Data: availability, download scripts, preprocessing scripts, licenses, checksums.
- Hard-coded absolute paths, secrets, missing files, missing checkpoints.
- Config for every table/figure in the paper; one command per result.
- Run it: smoke test, unit tests, small-scale rerun. Record outcome.
- Variance: multiple seeds? mean ± std? Are reported results best-of-N?

## D. Experimental/statistical soundness in code
- Baselines run with same data, budget, tuning effort, and preprocessing as proposed method.
- Fair hyperparameter search for baselines. Copied numbers from other papers under different protocols.
- Significance tests, confidence intervals, effect sizes, multiple-comparison correction.
- Class imbalance handling and metric appropriateness.
- Ablation scripts exist for each claimed component.

## E. Engineering quality
- Structure, modularity, duplication, naming, type hints, error handling, logging.
- Tests and CI; coverage of critical paths.
- Performance bugs, memory leaks, inefficient loops that affect reported runtime/FLOP claims.
- Reported compute/time/params match measured values.

## F. Security, ethics, legal
- Hard-coded keys/tokens, unsafe pickle/eval/exec, unvalidated downloads.
- LICENSE present and compatible with dependencies/datasets; copied code attribution.
- PII / sensitive data in repo; consent and IRB where applicable.

## G. Documentation
- README: install, data, train, eval, expected results, hardware, runtime.
- Comments explaining non-obvious choices; model/dataset cards.
- Git history: suspicious large late changes, deleted results, force-pushed fixes.
