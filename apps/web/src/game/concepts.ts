/** P16.05: the names shown for the server's concept ids. P16.07 to P16.12 add one line here per new detector. */
export const CONCEPT_LABEL: Record<string, string> = {
  fork: "Fork", // knight_fork until P16.07
  pin: "Pin", // P16.09
  skewer: "Skewer", // P16.09
  discovered_attack: "Discovered attack", // P16.10
  hanging_piece: "Hanging piece",
};

/** A readable name for any concept id, even one this build does not know yet ("back_rank" -> "Back rank"). */
export function conceptLabel(concept: string): string {
  const known = CONCEPT_LABEL[concept];
  if (known) return known;
  const words = concept.replace(/_/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}
