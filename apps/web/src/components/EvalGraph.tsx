import type { GameAnalysis } from "../game/analyseGame";
import { CLASS_LABEL, formatScore, MARK, moveLabel, sanOf, winSeries } from "../game/moveMarks";
import { cn } from "../lib/cn";

const W = 600;
const H = 120;
const DOT: Record<string, string> = { inaccuracy: "var(--color-accent-500)", mistake: "#e9a15f", blunder: "var(--color-danger)" };

/** P16.04: White's winning chances across the game. Click a point to jump to that move.
 *  The SVG is for mouse users; the table below it carries the same data for keyboard and screen-reader users. */
export function EvalGraph({ result, positions, current, onSelect, whiteStarts }: {
    result: GameAnalysis; positions: string[]; current: number | null; onSelect: (ply: number) => void; whiteStarts: boolean;
}) {
    const series = winSeries(result);
    const n = result.plies.length;
    if (!n) return null;
    const x = (i: number) => (i / n) * W;
    const y = (win: number) => H - (win / 100) * H;
    const line = series.map((w, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(w).toFixed(1)}`).join(" ");
    const area = `${line} L${W},${H} L0,${H} Z`;

    return (
        <div className="flex flex-col gap-2">
            <svg viewBox={`0 0 ${W} ${H}`} className="h-28 w-full rounded-lg border border-line bg-raised" preserveAspectRatio="none"
                role="img" aria-label="Evaluation graph: White's winning chances after every move. The same data is in the table below.">
                <path d={area} fill="var(--color-ink)" fillOpacity={0.85} />
                <line x1={0} x2={W} y1={H / 2} y2={H / 2} stroke="var(--color-muted)" strokeDasharray="4 4" strokeWidth={1} />
                {current !== null && <line x1={x(current + 1)} x2={x(current + 1)} y1={0} y2={H} stroke="var(--color-brand-400)" strokeWidth={2} />}
                {result.plies.map((p) => p.class && (
                    <circle key={p.ply} cx={x(p.ply + 1)} cy={y(series[p.ply + 1])} r={4} fill={DOT[p.class]} stroke="var(--color-surface)" strokeWidth={1.5} />
                ))}
                {result.plies.map((p) => (
                    // One invisible column per move: clicking anywhere above or below the point selects that move.
                    <rect key={`hit-${p.ply}`} data-testid={`graph-move-${p.ply}`} x={x(p.ply + 0.5)} y={0} width={W / n} height={H}
                        fill="transparent" className="cursor-pointer" onClick={() => onSelect(p.ply)} />
                ))}
            </svg>
            <details className="text-sm">
                <summary className="cursor-pointer text-muted hover:text-ink">Show the graph as a table</summary>
                <div className="mt-2 max-h-72 overflow-y-auto">
                    <table className="w-full border-collapse text-left">
                        <caption className="sr-only">Score after every move, from White's point of view</caption>
                        <thead className="text-xs text-muted">
                            <tr><th className="py-1 pr-2">Move</th><th className="pr-2">Played</th><th className="pr-2">Score after</th><th className="pr-2">Verdict</th><th>Best move</th></tr>
                        </thead>
                        <tbody>
                            {result.plies.map((p) => (
                                <tr key={p.ply} className={cn("border-t border-line", current === p.ply && "bg-brand-500/10")}>
                                    <td className="py-1 pr-2 font-mono text-xs text-muted">{moveLabel(p.ply, p.color, whiteStarts)}</td>
                                    <td className="pr-2">
                                        <button className="cursor-pointer rounded px-1 font-mono hover:bg-ink/5" onClick={() => onSelect(p.ply)}
                                            aria-label={`Show move ${moveLabel(p.ply, p.color, whiteStarts)} ${p.san}`}>{p.san}</button>
                                    </td>
                                    <td className="pr-2 font-mono tabular-nums">{formatScore(p.after)}</td>
                                    <td className="pr-2">{p.class ? `${CLASS_LABEL[p.class]} ${MARK[p.class]}` : ""}</td>
                                    <td className="font-mono">{p.class && p.best_uci ? sanOf(positions[p.ply], p.best_uci) : ""}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </details>
        </div>
    );
}
