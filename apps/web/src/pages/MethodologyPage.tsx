import type { ReactNode } from "react";
import { PageHeader } from "../components/layout/PageHeader";
import { Card } from "../components/ui/Card";
import { Stat } from "../components/ui/Feedback";

// A public, plain-language page. Every number here comes from evaluation/RESULTS.md (P12.06, P16.15).

// P16.15: one row per idea. Copy precision and recall (with their 95% intervals) from RESULTS.md; null = not measured yet.
// Status: "on", or "off: below the 85% bar" for a concept in DISABLED_DETECTORS (or a piece removed from FORK_PIECES).
const RESULTS: { idea: string; precision: string | null; recall: string | null; status: string }[] = [
  { idea: "Forks by a knight", precision: "88% and 100% (two runs)", recall: "88% and 100%", status: "on" },
  { idea: "Forks by a pawn or rook", precision: "100% (3 reports)", recall: "75%", status: "on (too few reports to measure well)" },
  { idea: "Forks by a bishop or king", precision: "no reports in the sample", recall: "no positives in the sample", status: "on (unmeasured)" },
  { idea: "Forks by a queen", precision: "60% and 40%", recall: "100% and 67%", status: "off: below the 85% bar" },
  { idea: "Pins", precision: "no reports in the sample", recall: "no positives in the sample", status: "on (unmeasured)" },
  { idea: "Skewers", precision: "100% (1 report)", recall: "100% (1 positive)", status: "on (too few reports to measure well)" },
  { idea: "Discovered attacks", precision: "50% and 67%", recall: "33% and 67%", status: "off: below the 85% bar" },
  { idea: "Mates in 1 or 2 (missed or allowed)", precision: "100% and 95%", recall: "100%", status: "on" },
  { idea: "Hanging pieces", precision: "89–100%", recall: "97%", status: "on" },
];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="border-t border-line pt-8 first:border-t-0 first:pt-0">
      <h2 className="font-serif text-2xl font-medium">{title}</h2>
      <div className="mt-4 flex flex-col gap-4 text-[15px] leading-relaxed text-ink/90">{children}</div>
    </section>
  );
}

export function MethodologyPage() {
  return (
    <article className="max-w-3xl">
      <PageHeader eyebrow="Methodology" title="How ChessLab works"
        description="Where the analysis runs, what it looks for, how a finding is verified, and how well it works on labelled positions." />
      <div className="flex flex-col gap-10">
        <Section title="Every move: where the analysis runs">
          <p>When you open a review, Stockfish 19 (the WebAssembly build) scores every move of the game in your browser, at depth 14.
            The free server has a fraction of one processor, so running the engine on every move of every game there would be
            slow for everyone; your browser does it in under a minute for a typical game. Only the scores are sent to the server,
            and it checks them against the game (one score per move, legal best moves, mate scores only where there is mate)
            before storing them. If you close the page, analysis stops; your games are kept.</p>
          <p>The server then computes, from those scores, the same three things Lichess shows, using formulas from Lichess's open
            source code (reimplemented, with credit to the Lichess project):</p>
          <ul className="flex list-disc flex-col gap-2 pl-5 marker:text-brand-500">
            <li><strong className="font-semibold">Winning chances</strong> from the engine score: 2 / (1 + e<sup>−0.00368208 × cp</sup>) − 1,
              between −1 and +1, with scores capped at ±10 pawns and any forced mate counted as the cap.</li>
            <li><strong className="font-semibold">Inaccuracy, mistake, blunder</strong>: your move lowered your winning chances by at least
              0.1, 0.2 or 0.3. Missing a forced mate, or allowing one, is graded by how good the position stays.</li>
            <li><strong className="font-semibold">Accuracy</strong> per player: each move scores 103.17 × e<sup>−0.04354 × (win % lost)</sup> − 3.17
              (+1, capped at 0–100), and the game's accuracy is the mean of a volatility-weighted mean and the harmonic mean of those.</li>
          </ul>
        </Section>

        <Section title="What we detect">
          <p>On your mistakes and blunders (at most 12 per game, blunders first), the server's own engine looks for a tactic that
            explains the move, in this order:</p>
          <ul className="flex list-disc flex-col gap-2 pl-5 marker:text-brand-500">
            <li><strong className="font-semibold">Mates:</strong> a forced mate in 1 or 2 that you missed, or that your move allowed.
              A mate on the back rank with the king shut in by its own pieces is called a back-rank mate. Such moves are checked
              even when they are only an inaccuracy.</li>
            <li><strong className="font-semibold">Forks</strong> by a pawn, knight, bishop, rook or king: a move that attacks two or more
              valuable pieces at once. Queen forks are switched off for now: too many of their reports were wrong (see below).</li>
            <li><strong className="font-semibold">Pins and skewers:</strong> a bishop, rook or queen move that lines up two of the
              opponent's pieces, winning the one in front (pin) or the one behind (skewer).</li>
            <li><strong className="font-semibold">Discovered attacks</strong> (moving one piece out of the way so that another one
              attacks, while the moved piece makes a second threat) are switched off for now: in the measurement below, too many
              of their reports were wrong.</li>
            <li><strong className="font-semibold">Tactics you allowed:</strong> forks, pins and skewers played by your opponent right
              after your move ("your move allowed a pin").</li>
            <li><strong className="font-semibold">Hanging pieces:</strong> moves that let your opponent capture one of your pieces,
              where you end at least 2 pawns down and a move at least 2 pawns better was available.</li>
          </ul>
          <p>Forks and hanging pieces are also searched in every game you import, without the browser analysis. When none of
            these ideas explains a mistake, the review says <em>No pattern identified</em> and shows the engine's best move: the
            move was still worse, but not because of one of the patterns ChessLab can prove. It is not a claim that there was
            no tactic.</p>
        </Section>

        <Section title="How a finding is verified">
          <ol className="flex flex-col gap-3">
            {[
              ["Candidate", "Board geometry alone proposes a few moves (at most 3 per idea and position): a move that attacks two worthwhile targets, lines two pieces up, or uncovers an attack."],
              ["Benefit", "Stockfish 15.1 at depth 14 (at most 0.5 s per move) finds a line that captures one of the targets and nets at least 2 pawns of material, or forces mate. Mates must replay to checkmate on the board."],
              ["Missed or allowed", "The idea scores at least 1.5 pawns better than the move you played, measured the same way (for allowed ideas: your move scores 1.5 pawns worse than the best move, and the opponent's best reply is the idea)."],
              ["Replay", "Every stored line is replayed and checked for legality before it is shown."],
            ].map(([k, v], i) => (
              <li key={k} className="flex gap-4 rounded-lg border border-line bg-card px-4 py-3">
                <span className="font-mono text-sm text-brand-400">{String(i + 1).padStart(2, "0")}</span>
                <span><strong className="font-semibold">{k}:</strong> {v}</span>
              </li>
            ))}
          </ol>
          <p>Hanging pieces use the same engine and limits. A quick check without the engine first skips every move after which
            none of your pieces worth 2 pawns or more can be won. For the rest, the move you played must score at least 2 pawns
            worse than the best move, the opponent's best reply must capture your piece, and you must still be at least 2 pawns
            down 6 moves (half-moves) into the engine's line.</p>
        </Section>

        <Section title="How well it works">
          <p>Each idea is measured on at least 150 labelled real-game positions. One whose reports are right less than 85% of the
            time (ChessLab's own bar) is switched off and marked so below. "Not measured yet" means its labelled sample is not
            finished: treat those findings with more caution until the numbers appear here.</p>
          <div className="overflow-x-auto rounded-lg border border-line">
            <table className="w-full text-left text-sm">
              <caption className="sr-only">Measured precision and recall per idea</caption>
              <thead className="bg-raised text-xs tracking-[0.08em] text-muted uppercase">
                <tr><th scope="col" className="px-3 py-2">Idea</th><th scope="col" className="px-3 py-2">Precision</th>
                  <th scope="col" className="px-3 py-2">Recall</th><th scope="col" className="px-3 py-2">Status</th></tr>
              </thead>
              <tbody className="divide-y divide-line">
                {RESULTS.map((r) => (
                  <tr key={r.idea}>
                    <th scope="row" className="px-3 py-2 font-medium">{r.idea}</th>
                    <td className="px-3 py-2">{r.precision ?? "not measured yet"}</td>
                    <td className="px-3 py-2">{r.recall ?? "not measured yet"}</td>
                    <td className="px-3 py-2">{r.status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p>How these were measured: for each idea, 170 or more turns from real Lichess games were labelled by an AI assistant
            with a deeper Stockfish search (depth 20, checked at depth 24) and checked again on 50 positions per idea with a
            different search; the detector then ran twice on every labelled turn ("two runs"). Positions where the deeper searches
            disagree are left out of the numbers. The labels have not yet been checked by a human reviewer.</p>
          <ul className="flex list-disc flex-col gap-2 pl-5 marker:text-brand-500">
            <li><strong className="font-semibold">Forks by any piece:</strong> 177 positions, 15 missed forks. All pieces together:
              precision 81% (95% interval 57–93%), recall 87% (62–96%). Queen forks made 5 reports with 2 or 3 wrong, mostly in positions
              where the move you played also forced mate, so they are switched off. A knight decision is waiting for the human review.</li>
            <li><strong className="font-semibold">Pins and skewers:</strong> 170 positions each. Missed pins and skewers worth 1.5 pawns
              turned out to be rare: no pin and one skewer, which the detector found. That is too few to measure them.</li>
            <li><strong className="font-semibold">Discovered attacks:</strong> 170 positions, 3 missed discovered attacks. The detector
              made 3 and 5 reports in the two runs, with 1 wrong in each; with so few reports a single wrong one is enough to switch an
              idea off.</li>
            <li><strong className="font-semibold">Mates:</strong> 170 positions, 20 missed or allowed mates in 1, all found (recall 100%,
              95% interval 84–100%). Precision 100% and 95%; 5 more reports depend on a long forced mate that only a deeper search
              sees (the position was already lost, or the move you played also mated, more slowly), and are left out as uncertain. If all of them were counted as wrong, precision would be about 80%.</li>
          </ul>
          <h3 className="font-serif text-lg font-medium">Knight forks (before forks by every piece)</h3>
          <p>These numbers were measured when only knight forks were detected.</p>
          <div className="grid gap-3 sm:grid-cols-3">
            <Stat label="Real-game recall" value="78–100%" note="7 to 9 of 9, across 4 runs" />
            <Stat label="Real-game precision" value="89–100%" note="at most 1 wrong report" />
            <Stat label="Puzzle agreement" value="80%" note="377 held-out puzzles" />
          </div>
          <p>Real games: 200 positions from 667 Lichess games, 9 of them labelled as missed knight forks. Across 4 evaluation runs
            the detector found 7 to 9 of those 9 (recall 78–100%) and made at most 1 wrong report (precision 89–100%).
            With only 9 positives the uncertainty is large: for example, 7 of 9 has a 95% interval of 45–94%.
            The labels were made by an AI assistant with engine help and have not yet been checked by a second, human reviewer.</p>
          <p>Lichess puzzles: on 377 held-out puzzles (179 tagged as knight forks, 198 with other themes), the detector agreed with
            the tag on 80% of them. It flagged none of the 198 others (precision 100%, 95% interval 96–100%) and about 58% of the
            179 knight-fork puzzles (95% interval 51–66%). Puzzle tags were themselves made by software, so this is agreement,
            not ground truth.</p>
          <h3 className="font-serif text-lg font-medium">Hanging pieces</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <Stat label="Real-game recall" value="97%" note="34 of 35, in both runs" />
            <Stat label="Real-game precision" value="89–100%" note="4 reports on borderline positions" />
            <Stat label="Puzzle agreement" value="88%" note="377 held-out puzzles" />
          </div>
          <p>Real games: 160 positions from 719 Lichess games, 35 of them labelled as hanging pieces and 4 as uncertain. In both runs
            the detector found 34 of the 35 (recall 97%, 95% interval 86–99%). Its only other reports were the 4 uncertain
            positions, all captures that start a mating attack or an even trade: precision is 89.5% if they are counted as wrong
            and 100% if counted as right. The one miss came out 1 centipawn under the threshold. None of the 120 positions the
            detector did not report was labelled a hanging piece. Most labelled positives come from positions the detector had
            already reported, so this says more about precision than about how many hanging pieces it misses. The labels were made
            by an AI assistant with engine help and have not yet been checked by a human reviewer.</p>
          <p>Lichess puzzles: on 377 held-out puzzles (198 tagged as hanging pieces, 179 knight forks), the detector agreed with the
            tag on 88%. It flagged 5 of the 179 knight-fork puzzles (precision 97%, 95% interval 93–99%) and about 80% of the
            198 hanging-piece puzzles (95% interval 73–86%). Most misses lose less than 2 pawns within 6 moves of the line.</p>
          <p className="text-sm text-muted">Results vary slightly between runs because the engine has a time limit per move; the full numbers are in
            evaluation/RESULTS.md in the source code.</p>
        </Section>

        <Section title="Limitations">
          <ul className="flex list-disc flex-col gap-2 pl-5 marker:text-brand-500">
            <li>Analysis uses a finite search budget. "Best line found" is strong evidence, not proof, and a borderline fork can be found in one run and missed in another.</li>
            <li>Counts of findings are detections under this pipeline, not a complete census of your mistakes.</li>
            <li>A hanging piece is reported only when the opponent's best reply is the capture. A loss that starts with a check, a fork or
              a pin is not counted, and a defended piece taken by a bigger piece (because recapturing loses even more) is missed.</li>
            <li>Only mates in 1 or 2 are explained. A capture that starts a longer mating attack is still reported as a hanging piece.</li>
            <li>Queen forks and discovered attacks are switched off because their measured precision was below 85%. Pins, skewers and
              bishop or king forks are on, but too rare in the labelled games to measure.</li>
            <li>A tactic counts only if the engine's line captures a target where it stands. If the target first moves away (for example
              by capturing with check) and is taken somewhere else, the idea is missed.</li>
            <li>Pins, skewers, discovered attacks, mates and allowed tactics are looked for only on your mistakes and blunders (and moves
              that missed or allowed a mate), at most 12 per game, and only after the browser has scored the game.</li>
            <li>The browser's scores decide which moves count as mistakes. A different device or engine version can give slightly
              different scores, so a borderline move can change class.</li>
            <li>Practice ratings are a provisional local scale. They are not your playing rating.</li>
            <li>Improvement in practice does not show improvement in tournament games.</li>
            <li>Everything works with the keyboard. Pieces on the board are moved with a pointer or touch, or by typing the move under the board (for example Nf3, exd5, O-O or g1f3).</li>
          </ul>
        </Section>

        <Section title="Third-party components">
          <Card className="divide-y divide-line text-sm">
            {[
              "Stockfish (GPLv3) for analysis and play: https://stockfishchess.org — source: https://github.com/official-stockfish/Stockfish",
              "Stockfish.js WebAssembly build (GPLv3): https://github.com/nmrugg/stockfish.js",
              "Lichess puzzle database (CC0): https://database.lichess.org/#puzzles",
              "python-chess (GPLv3), chess.js (BSD-2), react-chessboard (MIT), FastAPI (MIT), React (MIT)",
              "Tailwind CSS (MIT), lucide icons (ISC), Inter and Newsreader fonts (SIL OFL 1.1)",
              "My original minimax engine; piece-square tables adapted from Sunfish (GPLv3).",
            ].map((t) => <p key={t} className="px-4 py-3 break-words">{t}</p>)}
          </Card>
        </Section>

        <Section title="Your data">
          <p>Guest data is tied to a random token stored in this browser. Inactive guests are deleted after 30 days.
            Use "Delete my data" at any time. We never ask for chess-site passwords.</p>
          <p>Signing in with GitHub is optional. It keeps your data when you change devices or clear this browser: your
            guest data moves into the account, and the guest token stops working. ChessLab stores only your GitHub user id
            and login; it asks GitHub for no permissions and does not keep GitHub's access token. An account is kept until you
            delete it; "Delete my data" on any signed-in device deletes the account and all its data on every device.</p>
          <p>When you import, ChessLab reads only public games, and only from lichess.org or api.chess.com. It never contacts
            any other site, and entering a username does not prove you own that account.</p>
        </Section>
      </div>
    </article>
  );
}
