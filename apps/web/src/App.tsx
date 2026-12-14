import { ArrowRight, Crosshair, FlaskConical, ScanSearch, Swords, Target, Upload } from "lucide-react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppLayout } from "./components/layout/AppLayout";
import { ButtonLink } from "./components/ui/Button";
import { Card } from "./components/ui/Card";
import { EmptyState } from "./components/ui/Feedback";
import { AuthCallbackPage } from "./pages/AuthCallbackPage";
import { DemoPage } from "./pages/DemoPage";
import { GamesPage } from "./pages/GamesPage";
import { ImportPage } from "./pages/ImportPage";
import { MethodologyPage } from "./pages/MethodologyPage";
import { PlayPage } from "./pages/PlayPage";
import { PracticePage } from "./pages/PracticePage";
import { ProgressPage } from "./pages/ProgressPage";
import { ReviewPage } from "./pages/ReviewPage";

const STEPS = [
  { n: "01", icon: Swords, title: "Play or import", text: "Play the engine in your browser, or bring in your recent Lichess games or a PGN file." },
  { n: "02", icon: ScanSearch, title: "Verified findings", text: "Stockfish checks every candidate. A missed knight fork is only reported when the engine line proves it wins material." },
  { n: "03", icon: Target, title: "Targeted practice", text: "Practise the same idea on fresh puzzles chosen for your level, then take a blind test to see what you spot on your own." },
];

function Home() {
  return (
    <section>
      <div className="grid items-center gap-10 py-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)] lg:py-12">
        <div>
          <p className="font-mono text-xs tracking-[0.18em] text-brand-400 uppercase">Tactics laboratory</p>
          <h1 className="mt-3 font-serif text-4xl leading-tight font-medium tracking-tight sm:text-5xl">ChessLab</h1>
          <p className="mt-4 max-w-xl text-lg text-muted">
            Turn your games into evidence-backed tactical lessons, then practise the idea in new positions.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <ButtonLink to="/play" size="lg"><Swords aria-hidden="true" className="size-5" />Play now</ButtonLink>
            <ButtonLink to="/import" size="lg" variant="secondary"><Upload aria-hidden="true" className="size-5" />Analyse my games</ButtonLink>
            <ButtonLink to="/demo" size="lg" variant="ghost"><FlaskConical aria-hidden="true" className="size-5" />Explore a sample</ButtonLink>
          </div>
        </div>
        <Card className="p-5">
          <p className="font-mono text-xs tracking-[0.16em] text-muted uppercase">Current study</p>
          <div className="mt-4 flex items-start gap-4">
            <span className="flex size-11 shrink-0 items-center justify-center rounded-lg bg-brand-50 text-brand-400">
              <Crosshair aria-hidden="true" className="size-5" />
            </span>
            <div>
              <h2 className="font-serif text-xl font-medium">Missed knight forks</h2>
              <p className="mt-1 text-sm text-muted">
                A knight move that attacks two valuable pieces at once, where the engine's best line wins material or mates.
              </p>
            </div>
          </div>
          <ButtonLink to="/methodology" variant="ghost" size="sm" className="mt-4 -ml-3">
            How it is measured <ArrowRight aria-hidden="true" className="size-4" />
          </ButtonLink>
        </Card>
      </div>

      <ol className="mt-6 grid gap-4 md:grid-cols-3">
        {STEPS.map(({ n, icon: Icon, title, text }) => (
          <li key={n}>
            <Card className="h-full p-5">
              <div className="flex items-center justify-between">
                <Icon aria-hidden="true" className="size-5 text-brand-400" />
                <span className="font-mono text-xs text-muted">{n}</span>
              </div>
              <h2 className="mt-4 text-base font-semibold">{title}</h2>
              <p className="mt-1.5 text-sm text-muted">{text}</p>
            </Card>
          </li>
        ))}
      </ol>
    </section>
  );
}

function NotFound() {
  return <EmptyState level={1} icon={Crosshair} title="Page not found" description="That address does not lead anywhere in the lab."
    action={<ButtonLink to="/">Go home</ButtonLink>} />;
}

export default function App() {
  return (
    <BrowserRouter future={{ v7_startTransition: true, v7_relativeSplatPath: true }}>
      <AppLayout>
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/play" element={<PlayPage />} />
          <Route path="/import" element={<ImportPage />} />
          <Route path="/games" element={<GamesPage />} />
          <Route path="/review/:gameId" element={<ReviewPage />} />
          <Route path="/practice" element={<PracticePage />} />
          <Route path="/practice/:sessionId" element={<PracticePage />} />
          <Route path="/progress" element={<ProgressPage />} />
          <Route path="/demo" element={<DemoPage />} />
          <Route path="/methodology" element={<MethodologyPage />} />
          <Route path="/auth/callback" element={<AuthCallbackPage />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </AppLayout>
    </BrowserRouter>
  );
}
