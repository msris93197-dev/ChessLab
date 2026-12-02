import math

import pytest

from app.domain.pgn import PgnError, iter_games, parse_single, player_color_for
from app.explain.templates import move_label, move_phrase

# The Elo tests (P11) from the manual's version of this file are added in P11,
# together with their import, once app.learning.elo exists.


def test_move_labels():
    assert [move_label(p) for p in range(4)] == ["1.", "1...", "2.", "2..."]
    assert move_phrase(35) == "move 18 (Black)"


GOOD = '[White "alice"]\n[Black "bob"]\n[Result "1-0"]\n\n1. e4 e5 2. Qh5 Nc6 3. Bc4 Nf6 4. Qxf7# 1-0\n'
ILLEGAL = '[White "a"]\n[Black "b"]\n\n1. e4 e5 2. Ke3 Ke6 3. Kd5 *\n'


def test_parse_good_game():
    parsed = parse_single(GOOD)
    assert parsed.ply_count == 7
    assert parsed.moves_uci[0] == "e2e4"
    assert player_color_for(parsed, "Bob") == "black"
    assert len(parsed.fingerprint) == 40


def test_illegal_move_rejected():
    with pytest.raises(PgnError):
        parse_single(ILLEGAL)


def test_variant_rejected():
    with pytest.raises(PgnError):
        parse_single('[Variant "Atomic"]\n\n1. e4 e5 *\n')


def test_upload_reports_errors_per_game():
    results = list(iter_games(GOOD + "\n" + ILLEGAL + "\n" + GOOD, max_games=10))
    assert [err is None for _, _, err in results] == [True, False, True]
    assert not math.isnan(len(results))
