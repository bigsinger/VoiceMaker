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
        self.assertEqual(cfg["priority"], "original")
        self.assertFalse(cfg["untilTarget"])
        self.assertEqual(cfg["format"], "mp3")
        self.assertEqual(cfg["bitrate"], 128)
        self.assertFalse(cfg["subtitles"])

    def test_old_preferences_are_bounded(self):
        for options in [{}, {"fidelity": False}, {"priority": "speed"}, {"priority": "original"},
                        {"priority": "similarity", "untilTarget": True}]:
            for takes in range(6):
                cfg = settings(takes=takes, **options)
                self.assertEqual(cfg["priority"], "original")
                self.assertTrue(cfg["fidelity"])
                self.assertFalse(cfg["untilTarget"])
                self.assertEqual(cfg["takes"], takes or 5)
                self.assertEqual(cfg["requestedTakes"], takes)

    def test_design_has_no_reference(self):
        self.assertFalse(settings("V")["fidelity"])
        self.assertEqual(settings("V")["takes"], 1)
        self.assertEqual(settings("V", takes=3)["takes"], 3)
        self.assertTrue(settings("V", count=1)["fidelity"])
        self.assertEqual(settings("V", ids=["demo"])["takes"], 5)

    def test_invalid_options(self):
        for key, value in [("format", "../bad"), ("takes", -1), ("takes", True), ("bitrate", 257),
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
