# tiny-tetris

Play Tetris for points, with a program small enough to live inside a web page. Clearing lines one by
one is easy to do forever and worth almost nothing: the points are in clearing **four lines at once**,
and that means building high, leaving a well open and waiting for the I piece, without dying.

## Contract

At most **4,000 bytes** of JavaScript with a top-level function:

```js
function choose(rows, piece) {
  // rows: 20 numbers, top row first; bit x (1 << x) is the cell of column x, from 0 to 9
  // piece: 0 to 6, for I O T L J S Z
  return { rotation: 0, x: 3 };
}
```

- The pieces are dropped straight down, from the column you choose. There are no slides and no spins.
- You see the board and the current piece. **There is no preview.** Every next piece is drawn at random, with
  the same chance for the seven of them.
- `engine.js` is loaded before your code: `ROWS`, `COLS`, `PIECES`, `SHAPES` and
  `placements(rows, piece)`, which lists every legal move as `{ rotation, x, rows, lines }`, with the board after
  it (complete lines already removed). An answer that is not one of those moves ends the evaluation.
- A game ends after 500 pieces, or when the piece has no legal move. The points are kept.
- Plain JavaScript: no imports, no network, no clock, no randomness. You may keep state between calls, and
  `choose` is called with an empty board at the start of each game.
- At most **4 ms** of CPU per move, on average. The baseline takes 0.03 ms.

## Score (higher is better)

Mean points per game. Lines at once: 1 = 40, 2 = 100, 3 = 300, **4 = 1200**. 500 pieces fill 200 lines, so
a perfect player would make 60,000.

The feedback shows how the lines were cleared, how many games were lost and the time per move.

## Splits

- **dev** (scored here): 64 games with fixed seeds.
- **holdout** (hidden, checked by a human): 1,000 other games.

## Ideas worth trying

- Value a board by its shape: holes, depth of the well, how flat the rest is, how high it is.
- Look one piece ahead: average over the seven pieces the best move for each one.
- Be greedy for four lines while the board is low, and careful when it is high.
- Weights can be tuned, but a better idea of what a good board is wins more than tuning.
