"""Positive AND negative examples, written before trusting the detector."""

import chess

from app.analysis.forks import knight_fork_candidates

FORK_KING_ROOK = "r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1"  # Nc7+ forks Ke8 and Ra8


def test_finds_royal_fork_candidate():
    found = {c.move.uci(): c for c in knight_fork_candidates(chess.Board(FORK_KING_ROOK))}
    assert "d5c7" in found
    pieces = sorted(t.piece_type for t in found["d5c7"].targets)
    assert pieces == [chess.ROOK, chess.KING]


def test_single_target_is_not_a_fork():
    found = {c.move.uci() for c in knight_fork_candidates(chess.Board(FORK_KING_ROOK))}
    assert "d5f6" not in found  # check, but only the king is attacked


def test_defended_minor_pieces_are_not_targets():
    board = chess.Board("8/3k4/2b1b3/8/8/1N6/8/4K3 w - - 0 1")  # Nd4 hits two bishops the king defends
    assert knight_fork_candidates(board) == []


def test_undefended_minor_pieces_are_targets():
    board = chess.Board("7k/8/2b1b3/8/8/1N6/8/4K3 w - - 0 1")
    assert "b3d4" in {c.move.uci() for c in knight_fork_candidates(board)}


def test_pinned_knight_cannot_fork():
    board = chess.Board("4r1k1/8/8/1q6/r7/8/4N3/4K3 w - - 0 1")  # Ne2 pinned by Re8
    assert knight_fork_candidates(board) == []


def test_same_position_without_pin_forks():
    board = chess.Board("6kr/8/8/1q6/r7/8/4N3/4K3 w - - 0 1")
    assert "e2c3" in {c.move.uci() for c in knight_fork_candidates(board)}
