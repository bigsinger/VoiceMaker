"""Candidate ranking is independent of any target score."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "声屿工作台" / "core"))
import fidelity


def take(score, quality=.99, match=1):
    return dict(voice=score, quality=quality, match=match)


class FidelityTests(unittest.TestCase):
    def test_single_candidate_always_finishes(self):
        for score in (None, 0, 50, 89.99, 90, 100):
            self.assertEqual(fidelity.select([take(score)]), 0)

    def test_low_scores_choose_available_take(self):
        self.assertEqual(fidelity.select([take(57), take(66), take(64)]), 1)

    def test_no_voice_score_falls_back_to_quality(self):
        self.assertEqual(fidelity.select([take(None, .92), take(None, .98)]), 1)

    def test_voice_does_not_override_missing_words(self):
        self.assertEqual(fidelity.select([take(99, match=.8), take(70)]), 1)
        self.assertEqual(fidelity.select([take(99, quality=.95), take(70)]), 1)

    def test_temperature_stays_in_range(self):
        for base in (.3, .8, 1.3):
            for i in range(5):
                self.assertTrue(.3 <= fidelity.temperature(base, i) <= 1.3)
