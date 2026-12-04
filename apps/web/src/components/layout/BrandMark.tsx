import { cn } from "../../lib/cn";

/** Knight silhouette with a knight's-move "circuit trace" (two squares joined by an L). Decorative:
 *  the name always sits beside it. The same drawing, with fixed colours, is public/favicon.svg. */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg viewBox="115 60 445 570" aria-hidden="true" className={cn("h-9 w-auto shrink-0", className)}>
      <path
        fill="var(--color-brand-600)"
        fillRule="evenodd"
        d="M305 68 C350 80 375 100 390 118 C480 135 545 210 550 330 C552 400 505 430 480 480 C470 505 478 525 490 537
           L155 537 C170 460 230 380 320 320 C360 295 385 275 393 252 C370 290 320 310 260 312 C235 312 220 322 205 338
           C190 352 168 355 150 340 C128 320 128 295 150 275 L270 168 C285 156 300 146 312 138 Z
           M270 205 C285 202 305 192 318 180 C320 200 308 216 292 216 C282 216 274 212 270 205 Z"
      />
      <path fill="var(--color-brand-600)" d="M123 592 C123 570 133 557 152 557 L498 557 C515 557 525 570 525 592 L525 626 L123 626 Z" />
      <g fill="var(--color-brand-300)">
        <rect x="447" y="316" width="64" height="62" rx="4" />
        <rect x="292" y="460" width="64" height="62" rx="4" />
      </g>
      <path d="M450 347 L370 347 C342 347 324 365 324 393 L324 462" fill="none" stroke="var(--color-brand-300)" strokeWidth="22" />
    </svg>
  );
}
