# Amendment 1 to RULE.md: details of part 2, written before the first run
(RULE.md says 22h; it was written at about 20h20 of 26 Dec 2026.)
Tasks: same-person (records with name and birth date) and person-names (names in court documents). In both arms the statement, the starting program,
the evaluator and the feedback format are the same files (problems/). Nothing tells the agent where the data came from.
Arm I data. same-person: brmatch's generator as first committed (8155c6a, 20 Dec), before that project saw any real record, its "standard" profile, reduced to
name and birth date and written in capitals as registers are; a quarter of the people registered twice. person-names: a generator written by a fresh agent
(Claude Opus 5.6, no tools) from a description of the task alone (gen-prompt.txt); used as it came, unless it breaks a stated rule of form.
Arm R data. same-person: SE and AL 2020x2024, MS 2016x2020, TO 2012x2016 (57,317 records). person-names: 30 documents of LeNER-Br drawn at random from dev+train.
Closed real data. same-person: PB 2020x2024, ES 2016x2020, GO 2012x2016, MA 2008x2012, RO 2004x2008. person-names: the other 32 documents of dev+train and the
test documents of LeNER-Br. Neither arm sees it during the runs. It has been used in earlier projects, but no agent of these runs has seen it.
Runs: 4 per arm and task, seeds 1 to 4, 16 generations each, Claude Opus 5.6 at high effort without tools, evolab 0.6.1 with its defaults, one worker.
An arm's result = closed score of the best dev version of each run (first one if tied). A run that ends early counts as it is if it has at least 10 generations,
otherwise it is run again with the next seed.
T3 test: within each task the 8 runs are ranked by closed score; the statistic is the sum of the ranks of arm R over both tasks; exact permutation of the arm
labels within each task (70 x 70 cases), one-sided. T4 as in RULE.md, with "kept" = (closed score of the winner - closed score of the start) / (dev score of the winner - dev score of
the start). Both reported by task as well.
Time limits count CPU time, not wall time, because many runs share the computer.
Added before the first person-names run: arm I has as many marked names as arm R (the generator's documents are shorter, so there are more of them): make_docs.py.
