// The rules of the game. Rows are numbers: bit x is the cell of column x, and rows[0] is the top.
const ROWS = 20;
const COLS = 10;
const FULL = (1 << COLS) - 1;

// Cells [x, y] of each piece, y growing down.
const PIECES = [
  [[0, 0], [1, 0], [2, 0], [3, 0]], // I
  [[0, 0], [1, 0], [0, 1], [1, 1]], // O
  [[0, 0], [1, 0], [2, 0], [1, 1]], // T
  [[0, 0], [0, 1], [0, 2], [1, 2]], // L
  [[1, 0], [1, 1], [1, 2], [0, 2]], // J
  [[1, 0], [2, 0], [0, 1], [1, 1]], // S
  [[0, 0], [1, 0], [1, 1], [2, 1]], // Z
];

function shape(cells) {
  const left = Math.min(...cells.map(c => c[0]));
  const top = Math.min(...cells.map(c => c[1]));
  const masks = [];
  let width = 0;
  for (const [x, y] of cells) {
    masks[y - top] = (masks[y - top] || 0) | (1 << (x - left));
    width = Math.max(width, x - left + 1);
  }
  return { masks, width, key: masks.join() };
}

// SHAPES[piece] = its different rotations: { rotation, width, masks } with one mask per row, top first.
const SHAPES = PIECES.map(piece => {
  const found = [];
  let cells = piece;
  for (let rotation = 0; rotation < 4; rotation += 1) {
    const { masks, width, key } = shape(cells);
    if (!found.some(s => s.key === key)) found.push({ rotation, width, masks, key });
    cells = cells.map(([x, y]) => [y, -x]);
  }
  return found;
});

// Every legal move: { rotation, x, rows, lines }, where `rows` is the board after it.
function placements(rows, piece) {
  const moves = [];
  for (const { rotation, width, masks } of SHAPES[piece]) {
    const height = masks.length;
    for (let x = 0; x + width <= COLS; x += 1) {
      let y = -1;
      for (;;) {
        const next = y + 1;
        if (next + height > ROWS) break;
        let free = true;
        for (let i = 0; i < height; i += 1) if (rows[next + i] & (masks[i] << x)) free = false;
        if (!free) break;
        y = next;
      }
      if (y < 0) continue;
      const after = rows.slice();
      let lines = 0;
      for (let i = 0; i < height; i += 1) {
        after[y + i] |= masks[i] << x;
        if (after[y + i] === FULL) {
          after.splice(y + i, 1);
          after.unshift(0);
          lines += 1;
        }
      }
      moves.push({ rotation, x, rows: after, lines });
    }
  }
  return moves;
}
