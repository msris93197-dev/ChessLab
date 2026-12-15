import type { ReactNode } from "react";
import { PageHeader } from "../components/layout/PageHeader";
import { Card } from "../components/ui/Card";
import { Stat } from "../components/ui/Feedback";

// A public, plain-language page. Every number here comes from evaluation/RESULTS.md (P12.06).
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
        description="What the detector looks for, how a finding is verified, and how well it works on labelled positions." />
      <div className="flex flex-col gap-10">
        <Section title="What we detect">
          <p>Missed forks: positions where you could have played a move (with any piece: pawn, knight, bishop, rook, queen or
            king) that attacked two or more valuable pieces, and where the engine's best line shows a concrete material gain (or
            mate) that you did not get. A queen that one of its targets can simply take is not a fork.</p>
          <p>Hanging pieces: moves that let your opponent capture one of your pieces, either undefended or taken by a cheaper
            piece, where you end at least 2 pawns down and a move at least 2 pawns better was available.</p>
        </Section>

        <Section title="How a finding is verified">
          <ol className="flex flex-col gap-3">
            {[
              ["Candidate", "A legal knight move that attacks at least two worthwhile targets (king, rook, queen, or an undefended minor piece)."],
              ["Benefit", "Stockfish 15.1 at depth 14 (at most 0.5 s per move) finds a line that captures a forked piece and nets at least 2 pawns of material, or forces mate."],
              ["Missed", "The fork scores at least 1.5 pawns better than the move you played, measured the same way."],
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
          <h3 className="font-serif text-lg font-medium">Forks</h3>
          <p>These numbers were measured when only knight forks were detected. Forks by the other pieces are measured separately
            (P16.08) and will be shown here per piece.</p>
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
            <li>A capture that starts a mating attack is currently reported as a hanging piece, not as a mate.</li>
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
