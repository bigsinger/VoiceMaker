"""Selection and review logic without models, a GPU or a live user session."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "声屿工作台" / "core"))
import fidelity as goal


def take(voice, match=1., quality=1.):
    return dict(voice=voice, match=match, quality=quality)


def report(*scores):
    return dict(parts=[dict(score=s) for s in scores])


class FidelityTests(unittest.TestCase):
    def test_high_mean_does_not_mask_lower_segment(self):
        r = report(98, 89.99, 90)
        self.assertEqual(goal.review(r, [0, 1, 2]), [1])
        result = goal.summary(r, 3, 4, "kept")
        self.assertFalse(result["reached"])
        self.assertEqual(result["below"], [2])
        self.assertEqual(result["rounds"], 4)

    def test_redo_checks_only_requested_part_but_reports_whole_work(self):
        r = report(65, 90)
        self.assertEqual(goal.review(r, [1]), [])
        self.assertFalse(goal.summary(r, 2, 1, "scope")["reached"])

    def test_unavailable_score_is_not_success(self):
        r = report(97, None)
        self.assertEqual(goal.review(r, range(2)), [1])
        self.assertEqual(goal.summary(r, 2, 1, "limit")["unrated"], [2])
        result = goal.summary(None, 2, 1, "unavailable")
        self.assertFalse(result["reached"])
        self.assertEqual(result["unrated"], [1, 2])

    def test_no_loss_of_words_or_voice_score(self):
        old = take(80)
        self.assertFalse(goal.eligible(take(96, .8, .82), old, 80))
        self.assertFalse(goal.eligible(take(96, 1., .95), old, 80))
        self.assertFalse(goal.eligible(take(79), old, 80))
        self.assertFalse(goal.eligible(take(None), old, 80))
        self.assertTrue(goal.eligible(take(89.99), old, 80))
        self.assertTrue(goal.eligible(take(90), old, 89.99))

    def test_satisfactory_take_cannot_be_discarded_by_early_exit(self):
        candidates = [take(87), take(90, .98, .98)]
        self.assertTrue(goal.ready(candidates[1]))
        self.assertEqual(goal.select(candidates), 1)
        self.assertEqual(goal.select([take(96, .8, .79), take(81)]), 1)
        self.assertEqual(goal.select([take(None, .98, .98), take(None)]), 1)

    def test_temperature_keeps_varying_after_five_tries(self):
        values = [goal.temperature(.8, index) for index in range(12)]
        self.assertEqual(values[:5], [.8, .89, .72, .84, .67])
        self.assertEqual(values[:7], values[5:])
        self.assertEqual(goal.temperature(.31, 9), .3)
        self.assertEqual(goal.temperature(1.29, 11), 1.3)

    def test_all_pass_including_boundary(self):
        r = report(90, 92)
        self.assertEqual(goal.review(r, range(2)), [])
        self.assertTrue(goal.summary(r, 2, 2, "reached")["reached"])


if __name__ == "__main__":
    unittest.main()
