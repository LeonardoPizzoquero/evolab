# evolab

[![ci](https://github.com/LeonardoPizzoquero/evolab/actions/workflows/ci.yml/badge.svg)](https://github.com/LeonardoPizzoquero/evolab/actions/workflows/ci.yml)

**An algorithm-evolution arena where *any* AI agent is the mutator.**

[Português](README.pt-BR.md)

AlphaEvolve-style systems discover better algorithms with a simple loop:
*propose a program → score it with an evaluator that can't be fooled → keep
the good ones → repeat*. The open clones (OpenEvolve, ShinkaEvolve, ...) bake
an LLM API into the loop.

evolab moves the loop into **tools**. A problem is a folder holding a strict
evaluator. A shared archive keeps every candidate and its lineage. An
**MCP server** lets Claude Code, Codex, Cursor or your own agent act as the
mutator. No API keys are wired in, and you can mix agents and humans on the
same population.

```mermaid
flowchart LR
    A[(Archive<br/>every candidate)] -->|best and diverse parents| B[AI agent<br/>writes a new program]
    B --> C[Evaluator<br/>runs it and scores it]
    C -->|score and feedback| A
    A -.->|the winner, once| D{{Hidden holdout<br/>decides if the gain is real}}
```

```
agent ──problem()──────────▶ statement, contract, baseline, leaderboard
agent ──sample_parents()───▶ best + diverse candidates (code + per-instance metrics)
agent ──submit(code)───────▶ sandboxed evaluation on dev ─▶ archive ─▶ score + feedback
human ──evolab validate ID─▶ hidden holdout (never exposed to agents)
```

## First result: `log-compression`

Lossless compression of web, application and JSON-lines logs, using the
Python standard library only. The score counts the size of the code too
(Hutter-Prize style).

| Candidate | Idea | dev | holdout | vs `xz -9e` (holdout) |
|---|---|---|---|---|
| baseline | LZMA2, `xz -9e` settings | 12.686 | 11.136 | +0.00% |
| [lzma_tuned](examples/log-compression/lzma_tuned.py) | text-friendly LZMA2 params (pb=0, lp=0), best of 4 | 12.751 | 11.196 | +0.53% |
| [prefix_streams](examples/log-compression/prefix_streams.py) | shared prefix with previous line + 2 separate streams | **13.541** | **11.969** | **+7.48%** |

The holdout includes a log format (syslog) that never appears in dev. The
prefix transform still gains 9% on it, so it generalizes and did not just
memorize the dev formats. Both candidates were written by an agent through the
loop, in two iterations.

## Install

```bash
pip install "evolab[mcp] @ git+https://github.com/LeonardoPizzoquero/evolab"
```

## Use it from an agent (MCP)

Claude Code:

```bash
claude mcp add evolab -- evolab mcp
```

Or in any MCP client config (`.mcp.json`, Cursor, etc.):

```json
{ "mcpServers": { "evolab": { "command": "evolab", "args": ["mcp"] } } }
```

Then ask: *"Use evolab to improve log-compression. Sample parents, try ideas,
submit, and iterate."* The [skill](skills/evolab/SKILL.md) teaches Claude Code
the loop.

| Tool | What it does |
|---|---|
| `problems()` | list problems |
| `problem(name)` | statement, contract, baseline code, top-5 |
| `sample_parents(name, k)` | best + diverse candidates, with code and metrics |
| `evaluate(name, code)` | dry run on dev, not stored |
| `submit(name, code, parent_id, note)` | evaluate on dev and store (lineage + note) |
| `leaderboard(name, n)` | ranking |
| `candidate(id)` | code + metrics of one candidate |

## Use it from the shell

Every command accepts `--json`.

```bash
evolab problems
evolab show log-compression
evolab eval log-compression my_codec.py          # dry run
evolab submit log-compression my_codec.py --parent 3 --note "delta timestamps"
evolab top log-compression
evolab validate 7                                # hidden holdout, for humans
evolab audit log-compression                     # how much of the whole run's gain is real?
```

## Run the loop autonomously

`evolab evolve` runs the whole loop by itself, with a command-line coding agent
as the mutator. Each generation takes parents from the archive, asks the agent
for one new candidate (*refine*, *explore*, *combine* or *simplify*), evaluates
it on dev and stores it with its lineage. Everything is derived from the archive,
so a run that was interrupted continues when you start it again.

```bash
evolab evolve log-compression --model sonnet -g 50 --workers 3 --max-minutes 60
evolab top log-compression
evolab validate 42        # you decide what survives the hidden holdout
```

- `--agent claude` (the default) runs headless Claude Code with every tool
  disabled. Any other agent works: pass a command that reads the prompt on stdin
  and prints the reply, e.g. `--agent "my-agent --fast"`.
- The prompt holds the statement, the parents' code, scores and feedback, recent
  failures, and the reference files a problem declares in `problem.toml`
  (`context = [...]`), such as the library candidates may import.
- Candidates are Python by default. `language = "rust"` in `problem.toml` (or `c`, `cpp`, `go`,
  `javascript`, `typescript`) changes the prompts and the candidate file; the evaluator builds and
  runs it, and has to keep it contained.
- The holdout is never touched: validating winners stays a human decision.
- `--focus "..."` adds a goal to every prompt, e.g. `--focus "cut false merges; recall may not drop"`.
- `--json` prints one JSON line per generation, then a summary.

### Not getting stuck

A single population soon descends from one good idea and only polishes it. Since 0.6, `evolve`:

- keeps **three families** apart (`--families`). One in four generations of a family receives the best
  candidate of the others, to combine;
- gives a family a **fresh start** after five generations without a new best (`--patience`): it goes back
  to the baseline, is asked for a different design, and competes only with itself until it stalls too;
- asks for a **target score** in the ambitious generations, so that small adjustments don't look enough;
- **learns** which kinds of change bring new bests in this run, and asks for those more often;
- shows the **code size** when the problem declares a limit (`max_code_kb`).

The ideas come from the seven long runs behind the projects below and from Paradigm's
[Swarm Scaling Laws](https://www.paradigm.xyz/writing/swarm-scaling-laws). **They did not make a measurable
difference in our own test**: on `log-compression`, with three runs of 36 generations each, the mean of
the best dev scores was 24.99 with them and 24.95 with 0.5, and the new search won two of the three pairs.
The rule written before the test was enough to make it the default, but that is a tie in practice.
`--families 1` with a large `--patience` keeps a single population.

## Watch it happen

`evolab report` draws a run as one self-contained page: the score of every candidate, the new
bests with what each one changed, and the steps that led to the best one.

```bash
evolab evolve log-compression -g 50 --report run.html   # stays up to date during the run
evolab report log-compression --watch --open            # follow a run that is already going
evolab report log-compression -o run.svg                # only the chart, for a README or a post
```

![Dev score of the 63 candidates of a real run: it climbs from 0.99267 to 0.99585 in 17 steps](docs/images/brmatch-round-3.svg)

*A real run on brmatch's `tse-candidates`: the baseline, two candidates from a short trial, then 60
generations with Claude Sonnet. Most candidates don't beat the best one, and that is fine: the archive
keeps what works. These are dev scores. On the hidden holdout the winner scored 0.99226, against
0.98703 for the version it started from.*

The page has no scripts and makes no network requests, and what agents write is escaped. While a run
is live it reloads itself every 10 seconds.

## Is the gain real?

A run keeps whatever scores best on dev, so its dev gain is always flattering. `evolab audit` scores every
new best of a run on the hidden holdout and says which ones held up:

```
$ evolab audit log-compression
   id          dev      holdout    bytes  on the holdout
    1      12.6861      11.1360      395  start
    2      23.1801      20.4438     9431  rises
    3      24.3734      21.1836    13042  rises
  ...
   36      24.8480      21.5376    10010  rises

8 new best(s) on dev; on the holdout: 8 rises
holdout gain / dev gain: 86%
#3 already had 95% of the holdout gain: the new bests after it added little
```

We did this for 848 programs of 22 rounds. **21 of 22 winners were better on unseen data too**, 78% of the
new bests held up, and the late ones held up less often. In 16 more rounds, invented examples led to worse
algorithms than real ones. [The study](research/real-gains/README.md) has the predictions that failed, the
data and the code.

An audit shows the holdout many times. If you use it to choose a version, confirm that version on new data.

## Anti-cheating design

Agents *will* exploit a weak evaluator, so every problem must defend itself:

- The evaluation runs in a separate process with a timeout. The problem decides any extra isolation (log-compression runs `compress` and `decompress` in **different processes**, so state can't leak between them).
- A static check enforces an import allow-list and bans file, exec and introspection escapes.
- The code size counts in the score, so embedding the data doesn't pay.
- The holdout split, with **distribution shift**, is never exposed through MCP.
- The test suite includes cheating candidates that must be rejected.

This is a speed bump, not a security boundary. Run untrusted agents in a
container.

## Add a problem

A problem is a folder with `problem.toml`, `README.md`, `evaluator.py`,
`baseline.py` and optionally `prepare.py`. Point `EVOLAB_PROBLEMS` at your
folders. See [docs/writing-a-problem.md](docs/writing-a-problem.md).

## Roadmap

Problems coming next, each with a real-world payoff:

- `lean-proof-repair`: fix Lean proofs broken by Mathlib updates
- `test-case-reduction`: delta debugging with fewer oracle calls

## Another problem to try: `tiny-tetris`

A Tetris player in at most 4,000 bytes of JavaScript, with no preview of the next piece. Four lines at
once are worth 30 times a single line, so playing safe scores little. It needs Node.js on the PATH.

```bash
evolab evolve tiny-tetris -g 40 --workers 3
```

| 1,000 holdout games | Points per game | Lost before 500 pieces |
|---|---|---|
| baseline | 8,078 | 18.9% |
| [two_modes](examples/tiny-tetris/two_modes.js) | **35,828** | **6.1%** |

The best player of the first 48 generations scored 35,178 on dev but lost 19 of the 64 games. A second stage of 30
generations, in which a lost game was worth nothing, gave this one: it builds for four lines while the stack is
low and switches to survival when it is high. On dev it lost none of the 64 games; on the holdout, 61 of 1,000. It plays on
[the author's home page](https://www.leonardopizzoquero.dev/en).

## Used by

- [kerfplan](https://github.com/LeonardoPizzoquero/kerfplan): cutting plans for small shops. Its
  default solver came out of the `cutting-stock-1d` problem, which ships in that repository
  (point `EVOLAB_PROBLEMS` at its `evolab/` folder).
- [brmatch](https://github.com/LeonardoPizzoquero/brmatch): deduplication of Brazilian records.
  Its `tse-candidates` problem runs on real election data. The first `evolab evolve` run there
  (60 generations, Claude Sonnet, about 45 minutes) raised the F1 on a hidden holdout of other
  states and elections from 0.987 to 0.992. A precision-focused run (`--focus`) won again on a
  fresh holdout. Those evolved rules leaned on the shape of the election data, so they were
  rewritten by hand to count people instead of records, accepted on another holdout, and shipped
  as brmatch 0.3; an earlier hand-driven round is part of brmatch 0.2.

- [brpii](https://github.com/LeonardoPizzoquero/brpii): finds and masks Brazilian personal data. Its
  `lener-names` problem evolved the name detector for 60 generations on court documents. The winner
  was cut to about a quarter of its size by hand, and names masked entirely went from 72.8% to 92.8%
  on a corpus nobody tuned on (brpii 0.2).
- [brseek](https://github.com/LeonardoPizzoquero/brseek): keyword search for Brazilian Portuguese. Its
  0.1 failed the final test. The winner of 60 generations on `ptbr-retrieval` passed on two unseen
  collections, and a rewrite with its five simplest ideas passed on two others (brseek 0.2).
- [dejalog](https://github.com/LeonardoPizzoquero/dejalog): a compressor for logs and JSON, in Rust. In 60
  generations the mean ratio on parts of logs that the loop never saw went from 74.6 to 96.6.
- [brwhere](https://github.com/LeonardoPizzoquero/brwhere): reads Brazilian addresses and checks them against the
  census register. Five rules from the winner of 48 generations on `address-choice` were rewritten in the library. The
  first rewrite did not pass its final test; the corrected one did, on 6,647 addresses of two other states (brwhere 0.2).

## Contributing

See [AGENTS.md](AGENTS.md) for setup, checks and conventions. It applies to humans too.

## License

MIT
