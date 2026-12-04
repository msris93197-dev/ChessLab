// A public, plain-language page. Every number here comes from evaluation/RESULTS.md (P12.06).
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
        <li>Benefit: Stockfish 15.1 at depth 14 (at most 0.5 s per move) finds a line that captures a forked piece and nets at least 2 pawns of material, or forces mate.</li>
        <li>Missed: the fork scores at least 1.5 pawns better than the move you played, measured the same way.</li>
        <li>Every stored line is replayed and checked for legality before it is shown.</li>
      </ol>
      <h2>How well it works</h2>
      <p>Real games: 200 positions from 667 Lichess games, 9 of them labelled as missed knight forks. Across 4 evaluation runs
        the detector found 7 to 9 of those 9 (recall 78–100%) and made at most 1 wrong report (precision 89–100%).
        With only 9 positives the uncertainty is large: for example, 7 of 9 has a 95% interval of 45–94%.
        The labels were made by an AI assistant with engine help and have not yet been checked by a second, human reviewer.</p>
      <p>Lichess puzzles: on 377 held-out puzzles (179 tagged as knight forks, 198 with other themes), the detector agreed with
        the tag on 80% of them. It flagged none of the 198 others (precision 100%, 95% interval 96–100%) and about 58% of the
        179 knight-fork puzzles (95% interval 51–66%). Puzzle tags were themselves made by software, so this is agreement,
        not ground truth.</p>
      <p>Results vary slightly between runs because the engine has a time limit per move; the full numbers are in
        evaluation/RESULTS.md in the source code.</p>
      <h2>Limitations</h2>
      <ul>
        <li>Analysis uses a finite search budget. "Best line found" is strong evidence, not proof, and a borderline fork can be found in one run and missed in another.</li>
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