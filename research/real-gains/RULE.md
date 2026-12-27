# Are the gains of algorithms evolved by an AI real?
Written 26 Dec 2026, 22h, before the measurements below. Working folder: gap/.

## What was already known when this was written (so it proves nothing here)
- Final winners of most rounds on their hold-outs (names, logs, retrieval, row order, brmatch rounds, planets, meteors, tetris).
- Every version of the names round on LeNER's test set: 99% of the gain kept, 9 of 18 winning steps rose on closed data, 7 changed nothing, 2 fell.
- Planets and meteors: large gains on planted signals, small ones on real objects. This is where the idea of part 2 comes from.

## Words
version = one program saved by a round with a valid score. dev = the data that gave the score. closed = data of the same kind that the round never saw.
chain = the versions that were the best so far on dev, in order. step = one move along the chain. kept = (closed gain of the last of the chain) / (its dev gain),
both relative to the first version of the round. Scores are left in the unit of each problem.

## Part 1, all saved versions on closed data (a description of 11 problems, plus two tests)
Every valid version is scored on the closed data of its round with the round's own evaluator and the library of that time. Known faults in data are repaired
before scoring (brmatch round 4 uses the repaired 2004 files). A version that breaks on closed data counts as a failure and is reported.
 T1. In the rounds other than names, fewer than 70% of the winning steps rise on closed data. (Pooled share, 95% interval from resampling rounds.)
 T2. Steps in the second half of a chain rise on closed data less often than steps in the first half (paired by round, sign test).
 Also reported, with no test: kept by round; correlation of dev and closed over all versions; whether the dev winner is the closed winner and what the
 difference costs; size of the code against closed score.

## Part 2, imitation against reality (new runs; the claim that matters)
Same task, same starting program, same agent, same number of versions, same feedback format. The only difference is the dev data:
 arm I (imitation): examples made by a generator, as people do when they have no labels;  arm R (real): real labelled examples, about as many.
Both arms are then scored once on the same closed REAL data. At least 4 runs per arm and task, at least 2 tasks. Details and generators are written as an
amendment and frozen before the first run; the closed data is opened after the last run.
 T3 (main). The real gain of arm I is smaller than that of arm R (exact permutation test over runs within task, both tasks together, one-sided p < 0.05).
 T4. Arm I keeps less than half of its dev gain on real data, arm R more than half (medians over runs).
If T3 fails, the claim "imitation costs reality" is not supported and that is what will be written.

## Limits known beforehand
One tool (evolab), one family of models, problems chosen by us, several closed sets already used once for a decision. Part 1 describes; only part 2 tests.
