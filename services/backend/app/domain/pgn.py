"""PGN parsing and validation. Uploaded text is untrusted: bound it, replay it, reject what is not standard chess."""

import hashlib
import io
from collections.abc import Iterator
from dataclasses import dataclass, field

import chess
import chess.pgn

MAX_PLIES = 400  # longer games are rejected rather than analysed forever


class PgnError(ValueError):
    pass


@dataclass
class ParsedGame:
    pgn: str
    initial_fen: str
    moves_uci: list[str]
    white: str
    black: str
    result: str
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def ply_count(self) -> int:
        return len(self.moves_uci)

    @property
    def fingerprint(self) -> str:
        """Stable id for games that have no provider id (played games, uploads)."""
        raw = self.initial_fen + " " + " ".join(self.moves_uci)
        return hashlib.sha256(raw.encode()).hexdigest()[:40]


def _validate(game: chess.pgn.Game) -> ParsedGame:
    if game.errors:
        # python-chess does not raise on illegal moves; it records them and stops the mainline.
        raise PgnError(f"Unreadable or illegal move: {game.errors[0]}")
    variant = game.headers.get("Variant", "Standard").lower()
    if variant not in ("standard", "chess", "from position"):
        raise PgnError(f"Unsupported variant: {game.headers.get('Variant')}")
    board = game.board()  # honours a [FEN] header
    if not board.is_valid():
        raise PgnError("The starting position is not a legal chess position.")
    initial_fen = board.fen()
    moves: list[str] = []
    for move in game.mainline_moves():
        if move not in board.legal_moves:
            raise PgnError(f"Illegal move {move.uci()} at ply {len(moves) + 1}.")
        moves.append(move.uci())
        board.push(move)
        if len(moves) > MAX_PLIES:
            raise PgnError(f"Game is longer than {MAX_PLIES} plies.")
    if not moves:
        raise PgnError("The game has no moves.")
    exporter = chess.pgn.StringExporter(headers=True, variations=False, comments=False)
    return ParsedGame(
        pgn=game.accept(exporter),
        initial_fen=initial_fen,
        moves_uci=moves,
        white=game.headers.get("White", "?")[:80],
        black=game.headers.get("Black", "?")[:80],
        result=game.headers.get("Result", "*")[:8],
        headers=dict(game.headers),
    )


def parse_single(text: str) -> ParsedGame:
    game = chess.pgn.read_game(io.StringIO(text))
    if game is None:
        raise PgnError("No game found in the PGN text.")
    return _validate(game)


def iter_games(text: str, max_games: int) -> Iterator[tuple[int, ParsedGame | None, str | None]]:
    """Yields (index, parsed_game, error) so one bad game does not reject a whole upload."""
    stream = io.StringIO(text)
    for index in range(max_games):
        game = chess.pgn.read_game(stream)
        if game is None:
            return
        try:
            yield index, _validate(game), None
        except PgnError as exc:
            yield index, None, str(exc)


def player_color_for(parsed: ParsedGame, player_name: str | None) -> str | None:
    if not player_name:
        return None
    name = player_name.strip().lower()
    if parsed.white.lower() == name:
        return "white"
    if parsed.black.lower() == name:
        return "black"
    return None
