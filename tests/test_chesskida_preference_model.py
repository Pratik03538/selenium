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
                "engine_loss_pawns": 0.75,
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


    def test_rank_four_five_has_a_real_initial_style_prior(self):
        with tempfile.TemporaryDirectory() as directory:
            model = OnlinePreferenceModel(path=Path(directory) / "preference.json")
            self.assertGreaterEqual(model.weights["rank_two_three"], 0.72)
            self.assertGreaterEqual(model.weights["rank_four_five"], 0.48)
            self.assertGreaterEqual(model.weights["rank_six_ten"], 0.30)
            self.assertGreaterEqual(model.weights["rank_eleven_fifteen"], 0.12)
            self.assertAlmostEqual(model.weights["engine_loss_pawns"], -2.0)

    def test_v1_model_state_migrates_without_losing_feedback_samples(self):
        import json

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "preference.json"
            path.write_text(json.dumps({
                "version": 2,
                "samples": 11,
                "weights": {
                    "engine_loss_pawns": -3.25,
                    "rank_two_three": 0.36,
                    "rank_four_five": 0.04,
                    "rank_one_streak": -0.38,
                },
            }), encoding="utf-8")
            model = OnlinePreferenceModel(path=path)

            self.assertEqual(model.samples, 11)
            self.assertEqual(model.weights["engine_loss_pawns"], -2.0)
            self.assertGreaterEqual(model.weights["rank_two_three"], 0.72)
            self.assertGreaterEqual(model.weights["rank_four_five"], 0.48)
            self.assertLessEqual(model.weights["rank_one_streak"], -0.85)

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
