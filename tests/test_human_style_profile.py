from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from human_style_profile import AdaptiveHumanStyleController, internal_accuracy_from_cpl


class AdaptiveHumanStyleControllerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "profile.json"
        self.controller = AdaptiveHumanStyleController(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_cpl_indicator(self):
        self.assertEqual(internal_accuracy_from_cpl(40), 90.0)
        self.assertEqual(internal_accuracy_from_cpl(120), 70.0)
        self.assertIsNone(internal_accuracy_from_cpl(None))

    def test_accuracy_above_ceiling_widens_safe_variation(self):
        for _ in range(5):
            profile = self.controller.record_move(0, 1800)
        self.assertEqual(profile["accuracy"], 100.0)
        self.assertGreater(profile["variation_scale"], 1.0)

    def test_accuracy_below_floor_narrows_variation(self):
        for _ in range(5):
            profile = self.controller.record_move(200, 1800)
        self.assertEqual(profile["accuracy"], 50.0)
        self.assertLess(profile["variation_scale"], 1.0)

    def test_results_are_bot_relative_and_rating_scoped(self):
        for index in range(5):
            profile = self.controller.record_game_result("1-0", "white", f"g{index}", 1800)
        self.assertEqual(profile["wins"], 5)
        self.assertEqual(profile["match_score"], 1.0)
        self.assertEqual(profile["variation_scale"], 1.0)
        self.assertEqual(self.controller.profile(2200)["match_samples"], 0)

    def test_black_side_loss_and_draw(self):
        self.controller.record_game_result("1-0", "black", "loss", 1600)
        profile = self.controller.record_game_result("1/2-1/2", "black", "draw", 1600)
        self.assertEqual(profile["losses"], 1)
        self.assertEqual(profile["draws"], 1)
        self.assertEqual(profile["match_score"], 0.25)

    def test_game_result_is_idempotent(self):
        self.controller.record_game_result("1-0", "white", "same", 1800)
        profile = self.controller.record_game_result("1-0", "white", "same", 1800)
        self.assertEqual(profile["match_samples"], 1)

    def test_statistics_persist(self):
        for _ in range(5):
            self.controller.record_move(40, 2000)
        restored = AdaptiveHumanStyleController(self.path)
        profile = restored.profile(2000)
        self.assertEqual(profile["accuracy"], 90.0)
        self.assertEqual(profile["move_samples"], 5)

    def test_rating_bands_separate_samples(self):
        for _ in range(5):
            self.controller.record_move(0, 1800)
        self.controller.record_move(200, 2200)
        self.assertEqual(self.controller.profile(1800)["accuracy"], 100.0)
        self.assertEqual(self.controller.profile(2200)["move_samples"], 1)

    def test_each_rating_band_has_an_independent_rolling_window(self):
        controller = AdaptiveHumanStyleController(
            self.path, move_window=5, result_window=5
        )
        for index in range(6):
            controller.record_move(0, 1800)
            controller.record_move(200, 2200)
            controller.record_game_result("1-0", "white", f"a-{index}", 1800)
            controller.record_game_result("0-1", "white", f"b-{index}", 2200)
        lower = controller.profile(1800)
        higher = controller.profile(2200)
        self.assertEqual(lower["move_samples"], 5)
        self.assertEqual(higher["move_samples"], 5)
        self.assertEqual(lower["match_samples"], 5)
        self.assertEqual(higher["match_samples"], 5)
        self.assertEqual(lower["wins"], 5)
        self.assertEqual(higher["losses"], 5)

    def test_global_balanced_quality_uses_samples_from_all_opponents(self):
        for _ in range(3):
            self.controller.record_move(40, 1800)
        for _ in range(2):
            self.controller.record_move(40, 2600)

        profile = self.controller.profile()
        self.assertEqual(profile["rating_band"], "all-opponents")
        self.assertEqual(profile["accuracy"], 90.0)
        self.assertEqual(profile["move_samples"], 5)
        self.assertEqual(profile["accuracy_target"], 90.0)
        self.assertEqual(profile["variation_scale"], 1.0)

    def test_move_quality_target_band_is_88_to_92(self):
        for _ in range(5):
            profile = self.controller.record_move(40, None)
        self.assertEqual(profile["accuracy"], 90.0)
        self.assertEqual(profile["accuracy_band"], [88.0, 92.0])
        self.assertEqual(profile["state"], "bot-quality-on-target")


if __name__ == "__main__":
    unittest.main()
