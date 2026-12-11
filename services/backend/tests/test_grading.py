import chess
import pytest

from app.practice.grading import IllegalMove, grade_move, hint_for

# Position after the setup move: White to play Nc7+ (fork), Black king moves, Nxa8.
FEN = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"
SOLUTION = ["d5c7", "e8d7", "c7a8"]


def test_correct_first_move_auto_plays_reply():
    result = grade_move(FEN, SOLUTION, 0, "d5c7")
    assert result.outcome == "correct"
    assert result.opponent_reply == "e8d7"
    assert result.next_index == 2


def test_final_move_solves():
    assert grade_move(FEN, SOLUTION, 2, "c7a8").outcome == "solved"


def test_wrong_move_keeps_position():
    result = grade_move(FEN, SOLUTION, 0, "e1e2")
    assert result.outcome == "incorrect"
    assert result.fen == FEN
    assert result.next_index == 0


def test_illegal_move_raises():
    with pytest.raises(IllegalMove):
        grade_move(FEN, SOLUTION, 0, "d5d6")
    with pytest.raises(IllegalMove):
        grade_move(FEN, SOLUTION, 0, "not-a-move")


def test_any_checkmate_is_accepted():
    # Rb8# is mate, but the stored line expects a different move (Rb7): the mate still solves it.
    fen = "6k1/5ppp/8/8/8/8/8/1R4K1 w - - 0 1"
    assert chess.Board(fen).is_valid()
    assert grade_move(fen, ["b1b7", "g8f8"], 0, "b1b8").outcome == "solved"


def test_hints_get_more_specific():
    assert "knight" in hint_for(FEN, SOLUTION, 0, 1, "knight_fork").lower()
    assert "d5" in hint_for(FEN, SOLUTION, 0, 2, "knight_fork")
    assert "Nc7+" in hint_for(FEN, SOLUTION, 0, 3, "knight_fork")


def test_hanging_piece_hints_two_and_three_remain_useful():
    hanging_fen = "q7/5k2/8/8/8/8/8/R3K3 w - - 1 2"
    assert hint_for(hanging_fen, ["a1a8"], 0, 2, "hanging_piece") == "Move your rook on a1."
    assert hint_for(hanging_fen, ["a1a8"], 0, 3, "hanging_piece") == "The move is Rxa8."
