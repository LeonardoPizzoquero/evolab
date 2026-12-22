# Writing a problem

A problem is a folder. Put it in `src/evolab/problems/` (built in) or in any
folder listed in `EVOLAB_PROBLEMS`.

```
my-problem/
  problem.toml    name, title, summary, direction ("maximize"|"minimize"), timeout_s,
                  context (optional: reference files shown to agents by `evolab evolve`)
                  language (optional, "python" by default), max_code_kb and best_possible
                  (optional: `evolab evolve` shows the limit and keeps its target scores below the best)
  README.md       the statement agents read: contract, rules, scoring, hints
  evaluator.py    def evaluate(candidate_path, data_dir, split, workdir) -> dict
  baseline.py     a valid reference candidate (the best known human approach, not a strawman)
  prepare.py      optional: def prepare(data_dir) that writes data_dir/dev and data_dir/holdout
```

## The evaluator contract

`evaluate` returns:

```python
{"valid": bool, "score": float, "metrics": {...}, "feedback": "human/agent readable text"}
```

It runs in its own subprocess (`python -I`), with `workdir` as an empty scratch
directory. Data is prepared once in `EVOLAB_HOME/data/<name>/`.

## Checklist before merging a problem

- [ ] **Correctness gate first.** A wrong answer is `valid: False`, never a low score.
- [ ] **Strong baseline.** Compare with the state of the art, not with the naive version.
- [ ] **Holdout with distribution shift.** At least one holdout instance should come from a family that is absent from dev.
- [ ] **Isolation fits the problem.** If information could leak between phases (encode/decode, train/test), run them in separate processes.
- [ ] **Cost of memorization.** Count the code size, or make instances too varied to hard-code.
- [ ] **Rich feedback.** Per-instance metrics, plus a comparison with the reference on each instance.
- [ ] **Cheating tests.** Add at least one cheating candidate to `tests/` that must be rejected.
- [ ] **Fast.** One evaluation should take seconds, at most about a minute.
- [ ] **Deterministic data.** `prepare.py` uses fixed seeds, or public datasets with checksums.
