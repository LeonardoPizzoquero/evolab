// The classic weights for playing forever: low, flat and without holes.
function value(rows, lines) {
  let height = 0;
  let holes = 0;
  let bumps = 0;
  let previous = -1;
  for (let x = 0; x < COLS; x += 1) {
    let top = ROWS;
    for (let y = 0; y < ROWS; y += 1) {
      const filled = (rows[y] >> x) & 1;
      if (filled && top === ROWS) top = y;
      if (!filled && top < ROWS) holes += 1;
    }
    const column = ROWS - top;
    height += column;
    if (previous >= 0) bumps += Math.abs(column - previous);
    previous = column;
  }
  return 0.76 * lines - 0.51 * height - 0.36 * holes - 0.18 * bumps;
}

function choose(rows, piece) {
  let best = null;
  let top = -Infinity;
  for (const move of placements(rows, piece)) {
    const score = value(move.rows, move.lines);
    if (score > top) {
      top = score;
      best = move;
    }
  }
  return best;
}
