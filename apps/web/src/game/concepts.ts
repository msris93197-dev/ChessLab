/** P16.05: the names shown for the server's concept ids. P16.07 to P16.12 add one line here per new detector. */
export const CONCEPT_LABEL: Record<string, string> = {
  fork: "Fork", // knight_fork until P16.07
  pin: "Pin", // P16.09
  skewer: "Skewer", // P16.09
  discovered_attack: "Discovered attack", // P16.10
  mate: "Mate", // P16.11
  back_rank_mate: "Back-rank mate", // P16.11
  hanging_piece: "Hanging piece",
};

/** Concepts with puzzles to practise. P16.14 adds the new concepts once their puzzles are seeded; until then the
 * review hides "Practice this idea" for the others (the server would refuse them). */
export const PRACTICE_CONCEPTS = new Set(["fork", "hanging_piece"]);

/** How a finding is summed up in the review's list (P16.11: tactics your move allowed, not only ones you missed). */
export function findingSummary(f: { concept: string; kind: string; candidate_san: string; actual_san: string }): string {
  if (f.concept === "hanging_piece") return `left a piece hanging to ${f.candidate_san}`;
  if (f.kind === "allowed_tactic") return `${f.actual_san} allowed a ${conceptLabel(f.concept).toLowerCase()}`;
  return `missed ${f.candidate_san}`;
}

/** A readable name for any concept id, even one this build does not know yet ("back_rank" -> "Back rank"). */
export function conceptLabel(concept: string): string {
  const known = CONCEPT_LABEL[concept];
  if (known) return known;
  const words = concept.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
