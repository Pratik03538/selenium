"""Regression tests for opening-book rank diversity."""
import unittest
from unittest.mock import patch

import chess

from gm_book import GMBook


class FakeEntry:
    def __init__(self, move, weight):
        self.move = move
        self.weight = weight
        self.learn = 0


class FakeReader:
    def __init__(self, candidate_count=3):
        self.candidate_count = candidate_count

    def find_all(self, board):
        return [
            FakeEntry(move, 100 - index * 10)
            for index, move in enumerate(list(board.legal_moves)[:self.candidate_count])
        ]


class GMBookRankDiversityTests(unittest.TestCase):
    def setUp(self):
        self.book = GMBook("unused-opening-book.bin")
        self.book.loaded = True
        self.book.reader = FakeReader(candidate_count=3)

    def test_top_book_rank_is_limited_after_one_consecutive_pick(self):
        board = chess.Board()
        with patch("gm_book.random.choices", side_effect=lambda population, weights, k: [population[0]]):
            first = self.book.choose(board)
            board.push_san("e4")
            second = self.book.choose(board)
            board.push_san("e5")
            third = self.book.choose(board)

        self.assertEqual(first["rank"], 1)
        self.assertEqual(second["rank"], 2)
        self.assertEqual(third["rank"], 1)
        self.assertEqual(second["rank_type"], "book_weight")
        self.assertEqual(second["selection_pool_size"], 2)

    def test_single_entry_book_is_never_blocked(self):
        self.book.reader = FakeReader(candidate_count=1)
        board = chess.Board()
        with patch("gm_book.random.choices", side_effect=lambda population, weights, k: [population[0]]):
            results = [self.book.choose(board) for _ in range(4)]
        self.assertEqual([item["rank"] for item in results], [1, 1, 1, 1])

    def test_game_reset_clears_book_rank_streak(self):
        board = chess.Board()
        with patch("gm_book.random.choices", side_effect=lambda population, weights, k: [population[0]]):
            self.book.choose(board)
            self.assertEqual(self.book._rank_one_streak, 1)
            self.book.reset_game()
            self.assertEqual(self.book._rank_one_streak, 0)
            self.assertEqual(self.book.choose(board)["rank"], 1)

    def test_shared_engine_streak_also_limits_top_book_rank(self):
        board = chess.Board()
        with patch("gm_book.random.choices", side_effect=lambda population, weights, k: [population[0]]):
            selected = self.book.choose(board, consecutive_rank1=1)
        self.assertEqual(selected["rank"], 2)
        self.assertEqual(selected["selection_pool_size"], 2)

    def test_book_weights_are_tempered_to_reduce_top_record_dominance(self):
        board = chess.Board()
        captured = {}

        def choose_first(population, weights, k):
            captured["weights"] = list(weights)
            return [population[0]]

        with patch("gm_book.random.choices", side_effect=choose_first):
            self.book.choose(board)

        self.assertAlmostEqual(
            captured["weights"][0] / captured["weights"][1],
            (100.0 / 90.0) ** 0.70,
        )


if __name__ == "__main__":
    unittest.main()
