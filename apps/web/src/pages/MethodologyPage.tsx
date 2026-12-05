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
          <p>Missed knight forks: positions where you could have played a knight move that attacked two or more
            valuable pieces, and where the engine's best line shows a concrete material gain (or mate) that you did not get.</p>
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
        </Section>

        <Section title="How well it works">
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
          <p className="text-sm text-muted">Results vary slightly between runs because the engine has a time limit per move; the full numbers are in
            evaluation/RESULTS.md in the source code.</p>
        </Section>

        <Section title="Limitations">
          <ul className="flex list-disc flex-col gap-2 pl-5 marker:text-brand-500">
            <li>Analysis uses a finite search budget. "Best line found" is strong evidence, not proof, and a borderline fork can be found in one run and missed in another.</li>
            <li>Counts of findings are detections under this pipeline, not a complete census of your mistakes.</li>
            <li>Practice ratings are a provisional local scale. They are not your playing rating.</li>
            <li>Improvement in practice does not show improvement in tournament games.</li>
            <li>Keyboard navigation works for pages, game setup, move replay, and buttons, but moving pieces on the board in Play and Practice requires pointer or touch input due to limited keyboard support in react-chessboard v4.</li>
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
        </Section>
      </div>
    </article>
  );
}
