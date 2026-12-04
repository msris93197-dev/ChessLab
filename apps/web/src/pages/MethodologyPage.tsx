// A public, plain-language page. Replace every [bracketed] value with your measured numbers.
export function MethodologyPage() {
  return (
    <article className="prose">
      <h1>How ChessLab works</h1>
      <h2>What we detect</h2>
      <p>Missed knight forks: positions where you could have played a knight move that attacked two or more
        valuable pieces, and where the engine's best line shows a concrete material gain (or mate) that you did not get.</p>
      <h2>How a finding is verified</h2>
      <ol>
        <li>Candidate: a legal knight move that attacks at least two worthwhile targets (king, rook, queen, or an undefended minor piece).</li>
        <li>Benefit: Stockfish [version] at depth [N] / [T] s per move finds a line that captures a forked piece and nets at least 2 pawns of material, or forces mate.</li>
        <li>Missed: the fork scores at least 1.5 pawns better than the move you played, measured the same way.</li>
        <li>Every stored line is replayed and checked for legality before it is shown.</li>
      </ol>
      <h2>How well it works</h2>
      <p>On [N] independently labelled positions from real games: precision [x]% (95% CI [a–b]%), recall [y]% (95% CI [c–d]%).
        On Lichess puzzles tagged "fork" with a knight move: theme agreement [z]%. Puzzle tags were themselves made by software,
        so this is agreement, not ground truth.</p>
      <h2>Limitations</h2>
      <ul>
        <li>Analysis uses a finite search budget. "Best line found" is strong evidence, not proof.</li>
        <li>Counts of findings are detections under this pipeline, not a complete census of your mistakes.</li>
        <li>Practice ratings are a provisional local scale. They are not your playing rating.</li>
        <li>Improvement in practice does not show improvement in tournament games.</li>
      </ul>
      <h2>Third-party components</h2>
      <ul>
        <li>Stockfish (GPLv3) for analysis and play: https://stockfishchess.org — source: https://github.com/official-stockfish/Stockfish</li>
        <li>Stockfish.js WebAssembly build (GPLv3): https://github.com/nmrugg/stockfish.js</li>
        <li>Lichess puzzle database (CC0): https://database.lichess.org/#puzzles</li>
        <li>python-chess (GPLv3), chess.js (BSD-2), react-chessboard (MIT), FastAPI (MIT), React (MIT)</li>
        <li>My original minimax engine; piece-square tables adapted from Sunfish (GPLv3).</li>
      </ul>
      <h2>Your data</h2>
      <p>Guest data is tied to a random token stored in this browser. Inactive guests are deleted after 30 days.
        Use "Delete my data" at any time. We never ask for chess-site passwords.</p>
    </article>
  );
}