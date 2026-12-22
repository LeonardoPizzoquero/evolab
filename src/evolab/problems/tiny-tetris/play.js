// node play.js ENGINE CANDIDATE FIRST_SEED GAMES PIECES -> prints RESULT {json}
// The engine, the candidate and the games run in one empty context: no host object reaches the candidate.
const fs = require('node:fs');
const vm = require('node:vm');

const [engine, candidate, first, games, pieces] = process.argv.slice(2);
const POINTS = [0, 40, 100, 300, 1200];

const referee = `
(() => {
  const legal = placements;
  const listOf = JSON.stringify;
  const player = (() => {
    ${fs.readFileSync(candidate, 'utf8')}
    return choose;
  })();
  return (seed, pieces, points) => {
    let state = seed >>> 0;
    const draw = () => {
      state = (state + 0x6d2b79f5) >>> 0;
      let t = state;
      t = Math.imul(t ^ (t >>> 15), t | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return Math.floor((((t ^ (t >>> 14)) >>> 0) / 4294967296) * 7);
    };
    let rows = new Array(20).fill(0);
    const clears = [0, 0, 0, 0, 0];
    let score = 0;
    let played = 0;
    while (played < pieces) {
      const piece = draw();
      const moves = legal(rows, piece);
      if (!moves.length) break;
      const answer = player(rows.slice(), piece);
      const move = answer && moves.find(m => m.rotation === answer.rotation && m.x === answer.x);
      if (!move) return listOf({ illegal: true, piece });
      rows = move.rows;
      clears[move.lines] += 1;
      score += points[move.lines];
      played += 1;
    }
    return listOf({ score, played, clears });
  };
})()`;

const context = vm.createContext(Object.create(null), { codeGeneration: { strings: false, wasm: false } });
vm.runInContext(fs.readFileSync(engine, 'utf8'), context);
const start = process.cpuUsage();
const play = vm.runInContext(referee, context);
const results = [];
for (let i = 0; i < Number(games); i += 1) {
  const text = String(play(Number(first) + i * 7919, Number(pieces), POINTS));
  const result = JSON.parse(text);
  results.push(result);
  if (result.illegal) break;
}
const { user, system } = process.cpuUsage(start);
console.log(`RESULT ${JSON.stringify({ results, cpuMs: (user + system) / 1000 })}`);
