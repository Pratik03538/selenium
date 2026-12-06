"""Tests for the online ML preference model used above Stockfish candidates."""
import tempfile
import unittest
from pathlib import Path

from chesskida_preference_model import OnlinePreferenceModel


class OnlinePreferenceModelTests(unittest.TestCase):
    def test_engine_loss_dominates_small_rank_preference(self):
        with tempfile.TemporaryDirectory() as directory:
            model = OnlinePreferenceModel(path=Path(directory) / "preference.json")
                best = model.score({"engine_loss_pawns": 0.0})
            lower_quality = model.score({
                "engine_loss_pawns": 0.25,
                "rank_two_three": 1.0,
            })
            self.assertGreater(best, lower_quality)

    def test_rank_two_three_gets_a_small_preference_when_quality_is_equal(self):
        with tempfile.TemporaryDirectory() as directory:
            model = OnlinePreferenceModel(path=Path(directory) / "preference.json")
            best = model.score({"engine_loss_pawns": 0.0})
            alternative = model.score({
                "engine_loss_pawns": 0.0,
                "rank_two_three": 1.0,
            })
            self.assertGreater(alternative, best)

    def test_bad_cpl_feedback_reduces_the_style_preference_weight(self):
        with tempfile.TemporaryDirectory() as directory:
            model = OnlinePreferenceModel(path=Path(directory) / "preference.json")
            before = model.weights["rank_two_three"]
            state = model.observe(
                {"rank_two_three": 1.0},
                {"rank_two_three": 0.0},
                180.0,
            )
            self.assertLess(model.weights["rank_two_three"], before)
            self.assertEqual(state["samples"], 1)

    def test_good_cpl_feedback_reinforces_an_acceptable_alternative(self):
        with tempfile.TemporaryDirectory() as directory:
            model = OnlinePreferenceModel(path=Path(directory) / "preference.json")
            before = model.weights["rank_two_three"]
            model.observe(
                {"rank_two_three": 1.0},
                {"rank_two_three": 0.0},
                5.0,
            )
            self.assertGreater(model.weights["rank_two_three"], before)

    def test_learned_weights_persist_and_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preference.json"
            model = OnlinePreferenceModel(path=path)
            model.observe(
                {"rank_two_three": 1.0, "same_piece_repeat": 0.0},
                {"rank_two_three": 0.0, "same_piece_repeat": 1.0},
                15.0,
            )
            model.save()
            restored = OnlinePreferenceModel(path=path)
            self.assertEqual(restored.samples, 1)
            self.assertAlmostEqual(
                restored.weights["rank_two_three"],
                model.weights["rank_two_three"],
            )


if __name__ == "__main__":
    unittest.main()
