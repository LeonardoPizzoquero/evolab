# Are the gains of algorithms evolved by an AI real?

An AI that evolves a program keeps whatever scores best. The score it reports is therefore always
flattering, and most reports stop there. We kept every program of 22 evolab rounds on 10 problems, and
scored all 848 valid ones on data the AI never saw. Then we ran 16 new rounds to test one cause on purpose.

**Short answer: mostly yes.** 21 of 22 winners beat the program they started from on unseen data. Late
improvements are less reliable than early ones, and invented examples lead to worse algorithms than real ones.

## What we predicted, and what happened

The predictions and tests were written down before the measurements ([RULE.md](RULE.md),
[AMENDMENT.md](AMENDMENT.md)). Two held and two failed.

| | Prediction | Result | |
|---|---|---|---|
| T1 | fewer than 70% of the new bests also improve on unseen data | 77.8% of 212 (95% interval 68% to 86%) | **failed**: gains are more real than we expected |
| T2 | new bests of the first half of a run hold up more often than those of the second half | true in 14 of the 16 rounds that differ, p = 0.002 | held |
| T3 | rounds fed with real examples give better algorithms than rounds fed with invented ones | in both tasks, all 4 real rounds beat all 4 invented ones, p = 0.0002 | held |
| T4 | rounds fed with invented examples keep less than half of their gain on real data | they kept a median of 87% | **failed** |

![New bests of each problem that improved, changed nothing or got worse on unseen data](images/new-bests.svg)

![Share of new bests that improved on unseen data, first and second half of each run](images/halves.svg)

![Error left on real data after rounds with invented and with real examples](images/invented-or-real.svg)

## Found afterwards

These were explored with the results in hand, so treat them as leads:

- **Half of the new bests already give 97% of the gain** on unseen data (median of 21 rounds). The rest is
  mostly polish.
- **The size of an improvement says nothing about whether it is real.** Steps worth up to 1% of the total gain
  held up 78% of the time, larger ones 74%. We wanted a warning based on dev scores alone, and this ruled it out.
- **The problem matters most.** 93% of the new bests held up in log compression, 39% in search.

Use `evolab audit <problem>` to repeat the first part on your own run.

## How it was measured

- *New best*: a program that was the best on dev when it arrived. *Unseen* or *closed* data: the holdout of each
  problem, scored with the evaluator and the library of that time.
- Models: Claude Sonnet (`tse-3`, `tse-4`, `tse-6sonnet`), Claude Opus 5.5 (`tse-6opus`, the start of `names`) and
  Claude Opus 5.6 (the others). `tse-1` was driven by hand.
- New rounds: two tasks, 4 runs with invented and 4 with real examples, 16 generations each, same prompt, starting
  program and closed data. The invented records came from a generator written before its project had seen a real
  record; the invented documents from a generator that a separate agent wrote from the task description alone.
- As a check, the first program of every round was scored again on dev: all 22 gave the archived score (one
  differs in the sixth decimal, because its data had been repaired).

## Limits

- One tool, one family of models, and problems we chose. The rounds of the same problem are not independent.
  Counting problems instead of rounds, the interval of T1 is 61% to 89%.
- The real examples of part 2 come from the same sources as the closed data. T3 may partly measure "same source".
- The predictions were frozen with a local hash, not in a public registry. The result of the `names` round was known
  before they were written, so it is left out of T1 and T2. Several closed sets had already been used for one decision.
- For planets and meteors, the closed data holds planted signals, like the dev data. On real objects those gains
  were much smaller: 14 to 16 of 30 known planets, and 229 to 255 of 1,023 yearly returns of weak showers.
- Dev and closed scores of a round are not equally hard, so a kept share above 100% is possible.
- One round is missing: a river forecast whose closed data is still being collected.

## Files

| File | Contents |
|---|---|
| `versions.csv` | every version: round, parent, dev score, closed score, size |
| `new-runs.csv` | the 16 rounds of part 2 |
| `versions/*.jsonl.gz` | code and notes of 12 rounds. The code of the others is left out because it was written against records, texts or logs that cannot be redistributed |
| `analyse.py`, `charts.py` | repeat every number and chart: `python analyse.py --images` |

## Related work

- [What Do Evolutionary Coding Agents Evolve?](https://arxiv.org/abs/2605.20086) labels every edit of evolved
  programs in four frameworks.
- [The Winner's Curse in LLM Self-Improvement Loops](https://arxiv.org/abs/2610.09239) scores every candidate on
  held-out items, for prompts instead of programs.
- [Where Autonomy Belongs](https://arxiv.org/abs/2611.15309) protects the evaluator from the agent.
