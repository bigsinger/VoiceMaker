"""Offline checks for export choices, captions and generation strategy."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "声屿工作台" / "core"))
import outputs


def settings(engine="B", **kwargs):
    return outputs.settings(kwargs, engine, {"takes": 5})


class OutputTests(unittest.TestCase):
    def test_default(self):
        cfg = settings()
        self.assertEqual(cfg["priority"], "similarity")
        self.assertTrue(cfg["untilTarget"])
        self.assertEqual(cfg["format"], "mp3")
        self.assertEqual(cfg["bitrate"], 128)
        self.assertFalse(cfg["subtitles"])

    def test_priorities(self):
        original = settings(priority="original")
        self.assertTrue(original["fidelity"])
        self.assertFalse(original["untilTarget"])
        self.assertEqual(original["takes"], 5)
        fast = settings(priority="speed", takes=5)
        self.assertFalse(fast["fidelity"])
        self.assertEqual(fast["takes"], 1)
        self.assertFalse(settings(takes=2)["untilTarget"])
        self.assertFalse(settings(fidelity=False)["untilTarget"])
        self.assertTrue(settings(mode="refine", priority="speed")["untilTarget"])

    def test_design_has_no_target(self):
        for priority in outputs.PRIORITIES:
            v = settings("V", priority=priority)
            self.assertFalse(v["untilTarget"])
            self.assertFalse(v["fidelity"])
        self.assertTrue(settings("V", count=1)["untilTarget"])
        self.assertTrue(settings("V", ids=["demo"])["untilTarget"])

    def test_invalid_options(self):
        for key, value in [("format", "../bad"), ("priority", "more"), ("bitrate", 257),
                           ("subtitles", "false"), ("takes", 7)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                settings(**{key: value})

    def test_caption_timecodes_come_from_final_samples(self):
        cues = outputs.subtitles([
            dict(sample=3600, length=24000, text="海面"),
            dict(sample=24000 * 3599, length=36000, text="起雾了。")
        ], 24000)
        self.assertEqual(cues, "1\n00:00:00,150 --> 00:00:01,150\n海面\n\n"
                               "2\n00:59:59,000 --> 01:00:00,500\n起雾了。\n")

    def test_file_discovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                outputs.audio(folder)
            (folder / "成品.mp3").touch()
            self.assertEqual(outputs.files(folder), ["mp3"])
            self.assertEqual(outputs.audio(folder).suffix, ".mp3")
            (folder / "成品.wav").touch()
            self.assertEqual(outputs.audio(folder).suffix, ".wav")
            self.assertEqual(outputs.FORMATS["both"], ("wav", "mp3"))

    def test_elapsed_time(self):
        for seconds, expected in [(3.45, "3.45 秒"), (59.99, "59.99 秒"), (60, "1 分钟"),
                                  (61, "1 分钟 1 秒"), (3600, "1 小时"),
                                  (3661, "1 小时 1 分钟 1 秒")]:
            self.assertEqual(outputs.duration(seconds), expected)


if __name__ == "__main__":
    unittest.main()
