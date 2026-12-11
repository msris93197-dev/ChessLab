import { Crosshair, EyeOff } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ApiError, api } from "../api/client";
import type { PracticeConcept, Progress } from "../api/types";
import { PageHeader } from "../components/layout/PageHeader";
import { Button } from "../components/ui/Button";
import { Card, Panel } from "../components/ui/Card";
import { Badge, ErrorState, Loading, Stat } from "../components/ui/Feedback";
import { BLIND_TEST_LENGTH } from "./PracticePage";

const pct = (v: number | null) => (v === null ? "–" : `${Math.round(v * 100)}%`);

export function ProgressPage() {
  const navigate = useNavigate();
  const [data, setData] = useState<Progress | null>(null);
  const [concepts, setConcepts] = useState<PracticeConcept[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    Promise.all([api<Progress>("/v1/progress"), api<PracticeConcept[]>("/v1/practice/concepts")])
      .then(([progress, availableConcepts]) => { setData(progress); setConcepts(availableConcepts); })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load your progress."));
  }, []);
  if (error) return <ErrorState message={error} />;
  if (!data || !concepts) return <Loading />;
  return (
    <section>
      <PageHeader eyebrow="Progress" title="Your progress" description={data.note}
        actions={<Button onClick={() => navigate("/practice?mode=assessment&test=1")}>
          <EyeOff aria-hidden="true" className="size-4" />Take a blind test ({BLIND_TEST_LENGTH} puzzles)
        </Button>} />
      <p className="-mt-4 mb-8 text-sm text-muted">No theme, no hints: shows whether you spot the idea on your own.</p>

      <div className="flex flex-col gap-6">
        {concepts.map((concept) => {
          const c = data.concepts.find((item) => item.concept === concept.concept);
          if (!c) return null;
          return (
          <Card key={concept.concept} className="overflow-hidden">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line bg-panel px-5 py-4">
              <h2 className="flex items-center gap-2 font-serif text-xl font-medium">
                <Crosshair aria-hidden="true" className="size-5 text-brand-400" />{concept.label}
              </h2>
              {c.provisional && <Badge tone="accent">provisional</Badge>}
            </div>
            {c.practice_exercises_available === 0 && c.assessment_exercises_available === 0 && (
              <p className="px-5 pt-5 text-sm text-muted">No {concept.concept.replaceAll("_", "-")} exercises yet.</p>
            )}
            <div className="grid gap-3 p-5 sm:grid-cols-3">
              <Stat label="Practice rating" value={c.rating === null ? "not rated yet" : Math.round(c.rating)}
                note={`based on ${c.rating_attempts} exercises`} />
              <Stat label="Practice first-try solves" value={`${c.practice.first_try_unassisted} / ${c.practice.attempts}`}
                note={`${pct(c.practice.rate)} solved first try without hints`} />
              <Stat label="Blind assessment" value={`${c.assessment.first_try_unassisted} / ${c.assessment.attempts}`}
                note={`${pct(c.assessment.rate)} solved first try`} />
            </div>
            <div className="px-5 pb-5">
              <Panel title="Real-game findings" className="shadow-none">
                <Stat label="Verified findings" value={c.missed_in_games}
                  note={`in ${c.games_analyzed} analysed games${c.missed_per_10_games !== null ? ` (${c.missed_per_10_games.toFixed(1)} per 10 games)` : ""}`} />
              </Panel>
            </div>
            <div className="px-5 pb-5">
              <Panel title="Practice and blind assessment" className="shadow-none">
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[480px] text-sm">
                    <thead>
                      <tr className="text-left text-xs tracking-[0.12em] text-muted uppercase">
                        <th className="pb-2"><span className="sr-only">Mode</span></th><th className="pb-2">Attempts</th><th className="pb-2">First try, no hints</th><th className="pb-2">Avg. difficulty</th>
                      </tr>
                    </thead>
                    <tbody className="font-mono">
                      {([["Labelled practice", c.practice], ["Blind assessment", c.assessment]] as const).map(([label, s]) => (
                        <tr key={label} className="border-t border-line">
                          <th scope="row" className="py-2.5 pr-4 text-left font-sans font-medium">{label}</th>
                          <td className="py-2.5">{s.attempts}</td>
                          <td className="py-2.5">{s.first_try_unassisted} / {s.attempts} ({pct(s.rate)}){s.small_sample && <span className="ml-2 font-sans text-xs text-muted">small sample</span>}</td>
                          <td className="py-2.5">{s.mean_puzzle_rating ? Math.round(s.mean_puzzle_rating) : "–"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
            </div>
          </Card>
          );
        })}
      </div>
    </section>
  );
}
