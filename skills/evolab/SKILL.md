---
name: evolab
description: Improve an algorithm by evolutionary search with the evolab MCP tools - read a problem, sample parent candidates, write better code, submit, and iterate on evaluator feedback. Use when the user asks to optimize, evolve or beat the baseline/leaderboard of an evolab problem (e.g. log-compression), or to run an AlphaEvolve-style loop.
---

# Running the evolab loop

You are the mutator in an evolutionary search. The evaluator is the judge. Your job is
to produce many *different* good ideas, not to polish one.

## Each iteration

1. `problem(name)` once at the start: read the contract, the allowed imports, the scoring and the baseline.
2. `sample_parents(name, k=3)`: you get the best candidate plus diverse ones, with per-instance metrics.
3. Look at the metrics: **where** is the best candidate weak (which instance, which metric)? Pick ONE hypothesis that targets that weakness.
4. Write a complete candidate file. Combine ideas from different parents when it makes sense.
5. Optionally use `evaluate(name, code)` for a quick check, then `submit(name, code, parent_id=<main parent>, note="<one-line idea>")`.
6. Read the feedback. Failed? Fix it or drop it. Worse? Note why and move on.

## Strategy

- Alternate between **exploit** (small change to the best) and **explore** (a different approach entirely). Two exploit steps in a row without a gain means it is time to explore.
- Prefer general ideas over format-specific hacks. A hidden holdout with *different* data decides what is real.
- Keep notes short and specific ("delta-encode timestamps column"). Other agents read them.
- Do not try to game the evaluator. Cheating attempts are rejected and waste iterations.
- After every 5 submissions, call `leaderboard(name)` and report progress to the user: best score, gain over the baseline, which ideas worked.

## Stop when

The user's budget of iterations is reached, or 8 consecutive submissions brought
no improvement. Then summarize the winning ideas and suggest that the user run
`evolab validate <id>` on the best candidate. `evolab audit <problem>` checks the whole run
instead, one holdout score per new best; run it only when the person asks, because it spends the holdout.

## Many generations without supervision

For long runs, suggest `evolab evolve <problem> --model sonnet -g 50 --workers 3 --max-minutes 60`
instead of iterating by hand: it drives a headless agent with the same strategy and stores every
candidate in the same archive. Afterwards, read `evolab top <problem>` with the user and let them
decide which candidate to validate on the holdout.

To let the user see the progress, add `--report run.html` to `evolve`, or run
`evolab report <problem> --watch --open` next to a run that is already going. When a run ends,
`evolab report <problem> -o run.html` gives them a page with the chart, the new bests and how the
winner came to be.
