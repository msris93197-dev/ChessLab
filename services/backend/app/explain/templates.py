"""Deterministic explanations: every word is filled from verified evidence fields. No free text, no guessing."""

EXPLANATION_VERSION = "fork-template-v2"  # v2 (P16.07): names the forking piece, not always "knight"


def move_label(ply: int) -> str:
    """ply 0 -> '1.', ply 1 -> '1...', ply 2 -> '2.'"""
    number = ply // 2 + 1
    return f"{number}." if ply % 2 == 0 else f"{number}..."


def move_phrase(ply: int) -> str:
    """ply 0 -> 'move 1 (White)', ply 1 -> 'move 1 (Black)'"""
    return f"move {ply // 2 + 1} ({'White' if ply % 2 == 0 else 'Black'})"


def join_targets(targets: list[dict]) -> str:
    parts = [f"{t['piece']} on {t['square']}" for t in targets]
    if len(parts) == 1:
        return parts[0]
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def gain_text(material_gain: int, mate: int | None) -> str:
    if mate is not None and mate > 0:
        return f"forces checkmate in {mate}"
    pawns = "pawn" if material_gain == 1 else "pawns"
    return f"wins about {material_gain} {pawns} of material"


def explain_fork(
    *,
    ply: int,
    piece: str,
    candidate_san: str,
    actual_san: str,
    targets: list[dict],
    line_san: list[str],
    material_gain: int,
    mate: int | None,
    depth: int,
) -> str:
    reply = line_san[1] if len(line_san) > 1 else None
    continuation = " ".join(line_san[2:6])
    sentences = [
        f"On {move_phrase(ply)}, the {piece} move {candidate_san} was available.",
        f"It attacks the {join_targets(targets)} at the same time.",
    ]
    if reply:
        follow = f", then {continuation}" if continuation else ""
        sentences.append(f"After the strongest reply found, {reply}{follow}, it {gain_text(material_gain, mate)}.")
    else:
        sentences.append(f"It {gain_text(material_gain, mate)}.")
    sentences.append(f"You played {actual_san} instead.")
    sentences.append(f"(Best line found at search depth {depth}; this is strong evidence, not a mathematical proof.)")
    return " ".join(sentences)


def explain_line_tactic(
    *,
    ply: int,
    kind: str,
    piece: str,
    candidate_san: str,
    actual_san: str,
    front: dict,
    back: dict,
    line_san: list[str],
    material_gain: int,
    mate: int | None,
    depth: int,
) -> str:
    """P16.09: a missed pin or skewer, from the stored evidence only."""
    front_text, back_text = f"{front['piece']} on {front['square']}", f"{back['piece']} on {back['square']}"
    if kind == "pin":
        idea = f"It pins the {front_text} to the {back_text}: the {front['piece']} cannot move without exposing it."
    else:
        idea = f"It attacks the {front_text}, and when the {front['piece']} moves, the {back_text} behind it is exposed."
    reply = line_san[1] if len(line_san) > 1 else None
    continuation = " ".join(line_san[2:6])
    sentences = [f"On {move_phrase(ply)}, the {piece} move {candidate_san} was available.", idea]
    if reply:
        follow = f", then {continuation}" if continuation else ""
        sentences.append(f"After the strongest reply found, {reply}{follow}, it {gain_text(material_gain, mate)}.")
    else:
        sentences.append(f"It {gain_text(material_gain, mate)}.")
    sentences.append(f"You played {actual_san} instead.")
    sentences.append(f"(Best line found at search depth {depth}; this is strong evidence, not a mathematical proof.)")
    return " ".join(sentences)


def explain_discovered(
    *,
    ply: int,
    piece: str,
    line_piece: str,
    line_square: str,
    candidate_san: str,
    actual_san: str,
    discovered: dict,
    second: list[dict],
    captured: dict | None,
    line_san: list[str],
    material_gain: int,
    mate: int | None,
    depth: int,
) -> str:
    """P16.10: a missed discovered attack, from the stored evidence only."""
    opened = f"It moves the {piece} out of the way of your {line_piece} on {line_square}, which now attacks the "
    opened += f"{discovered['piece']} on {discovered['square']}"
    threats = []
    if captured:
        threats.append(f"takes the {captured['piece']} on {captured['square']}")
    if second:
        threats.append(f"attacks the {join_targets(second)}")
    opened += f", while the {piece} itself {' and '.join(threats)}."
    sentences = [f"On {move_phrase(ply)}, the {piece} move {candidate_san} was available.", opened]
    sentences.append("Two threats at once: the opponent can only answer one.")
    reply = line_san[1] if len(line_san) > 1 else None
    continuation = " ".join(line_san[2:6])
    if reply:
        follow = f", then {continuation}" if continuation else ""
        sentences.append(f"After the strongest reply found, {reply}{follow}, it {gain_text(material_gain, mate)}.")
    else:
        sentences.append(f"It {gain_text(material_gain, mate)}.")
    sentences.append(f"You played {actual_san} instead.")
    sentences.append(f"(Best line found at search depth {depth}; this is strong evidence, not a mathematical proof.)")
    return " ".join(sentences)


def explain_mate(*, ply: int, kind: str, mate_in: int, back_rank: bool, actual_san: str, line_san: list[str], depth: int) -> str:
    """P16.11: a missed or allowed checkmate in 1 or 2, from the stored line (which ends in checkmate on the board)."""
    moves = "1 move" if mate_in == 1 else f"{mate_in} moves"
    if kind == "missed":
        sentences = [
            f"On {move_phrase(ply)}, you had a forced checkmate in {moves}: {' '.join(line_san)}.",
            f"You played {actual_san} instead.",
        ]
    else:
        sentences = [
            f"On {move_phrase(ply)}, your move {actual_san} allowed checkmate in {moves}: {' '.join(line_san[1:])}.",
            "A different move would have avoided it.",
        ]
    if back_rank:
        whose = "the" if kind == "missed" else "your"
        sentences.append(f"It is a back-rank mate: {whose} king is shut in by its own pieces on the rank in front of it.")
    sentences.append(f"(Line found at search depth {depth} and replayed to checkmate on the board.)")
    return " ".join(sentences)


TACTIC_NAMES = {"fork": "fork", "pin": "pin", "skewer": "skewer", "discovered_attack": "discovered attack"}


def explain_allowed(
    *,
    ply: int,
    concept: str,
    piece: str,
    actual_san: str,
    reply_san: str,
    best_san: str,
    targets: list[dict],
    line_san: list[str],
    material_gain: int,
    mate: int | None,
    depth: int,
) -> str:
    """P16.12: a tactic your move allowed the opponent, from the stored evidence only."""
    sentences = [
        f"On {move_phrase(ply)}, your move {actual_san} allowed a {TACTIC_NAMES[concept]}: the opponent's {piece} move "
        f"{reply_san} aims at your {join_targets(targets)}."
    ]
    follow = " ".join(line_san[1:7])
    if mate is not None and mate > 0:
        sentences.append(f"After {follow}, they force checkmate in {mate}.")
    else:
        pawns = "pawn" if material_gain == 1 else "pawns"
        sentences.append(f"After {follow}, they win about {material_gain} {pawns} of material.")
    sentences.append(f"The engine preferred {best_san}, which avoided it.")
    sentences.append(f"(Best line found at search depth {depth}; this is strong evidence, not a mathematical proof.)")
    return " ".join(sentences)


def explain_hanging(*, ply: int, piece: str, square: str, capturing_move: str, material_lost: int, line_san: list[str]) -> str:
    """Describe a verified hanging piece using only the stored evidence."""
    line = " ".join(line_san[:6])
    pawns = "pawn" if material_lost == 1 else "pawns"
    return (
        f"On {move_phrase(ply)}, your move left the {piece} on {square} hanging. "
        f"The opponent could capture it with {capturing_move}, and the engine line "
        f"{line} leaves you about {material_lost} {pawns} down."
    )
