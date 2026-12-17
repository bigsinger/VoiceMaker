"""Fast source checks. No network, models or installed runtime required."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import posixpath
import re
import sys
import unittest
from urllib.parse import unquote, urlsplit
import wave
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "publish" / "_tools"))
import build


def local_links(text):
    for value in re.findall(r'\]\(([^)]+)\)|(?:src=|href=|url\()["\']([^"\']+)["\']', text):
        url = urlsplit(value[0] or value[1])
        if not url.scheme and not url.netloc and url.path:
            yield unquote(url.path)


class ProjectTests(unittest.TestCase):
    def test_markdown_and_local_links(self):
        for folder in (ROOT, ROOT / "docs", ROOT / "scripts", ROOT / "publish"):
            for doc in folder.glob("*"):
                if doc.suffix.lower() not in {".md", ".markdown", ".mdx"}:
                    continue
                data = doc.read_bytes()
                self.assertNotIn(b"\r", data, str(doc))
                for link in local_links(data.decode("utf-8")):
                    target = (doc.parent / link).resolve()
                    self.assertTrue(target.is_relative_to(ROOT) and target.exists(), f"{doc.name} -> {link}")

    def test_ui_and_examples(self):
        ui = build.APP / "ui"
        config = (ui / "profiles.js").read_text("utf-8-sig").strip()
        voices = json.loads(config.removeprefix("window.studioData=").removesuffix(";"))["voices"]
        ids = {row["id"] for row in voices}
        self.assertEqual(len(voices), len(ids))
        self.assertIn("demo", ids)
        for key in ids:
            path = ui / ("demo.wav" if key == "demo" else "voices/" + key + ".wav")
            self.assertEqual(path.read_bytes()[:4], b"RIFF")
        for link in local_links((build.APP / "工作台.html").read_text("utf-8-sig")):
            self.assertTrue((build.APP / link).is_file(), link)

    def test_study_cards_and_exercises(self):
        ui = build.APP / "ui"
        config = (ui / "profiles.js").read_text("utf-8-sig").strip()
        data = json.loads(config.removeprefix("window.studioData=").removesuffix(";"))
        stock = {v["id"]: v for v in data["voices"]}
        studies = data["studies"]
        self.assertEqual({s["name"] for s in studies}, {"石班瑜", "张艺", "叶清", "杨幂", "宝木中阳", "赵本山", "刘德华"})
        self.assertEqual(len({s["id"] for s in studies}), len(studies))
        self.assertEqual(len({s["practice"] for s in studies}), len(studies))
        for item in studies:
            self.assertRegex(item["id"], r"^study_[a-z]+$")
            self.assertNotIn(item["id"], stock)
            self.assertNotIn(item["name"], [v["name"] for v in stock.values()])
            self.assertEqual(urlsplit(item["url"]).scheme, "https")
            self.assertTrue(item["span"] and item["note"] and item["source"])
            exercise = stock[item["practice"]]
            self.assertTrue(exercise["transcript"])
            with wave.open(str(ui / "voices" / (exercise["id"] + ".wav"))) as f:
                self.assertEqual((f.getnchannels(), f.getsampwidth(), f.getframerate()), (1, 2, 24000))
                self.assertAlmostEqual(f.getnframes() / f.getframerate(), exercise["dur"], places=2)

    def test_scripts_and_voice_range(self):
        ui = build.APP / "ui"
        scripts = json.loads((ui / "library.js").read_text("utf-8-sig").strip()
                             .removeprefix("window.scriptsLibrary=").removesuffix(";"))
        self.assertEqual(len(scripts), len(set(t["title"] for t in scripts)))
        self.assertGreaterEqual(len(scripts), 18)
        poems = [s for s in scripts if s["genre"] == "十六行诗"]
        self.assertGreaterEqual(len(poems), 2)
        for s in poems:
            self.assertEqual(len([line for line in s["body"].splitlines() if line.strip()]), 16)
        self.assertTrue(any("乔布斯" in s["title"] and "转述" in s["by"] for s in scripts))
        data = json.loads((ui / "profiles.js").read_text("utf-8-sig").strip()
                          .removeprefix("window.studioData=").removesuffix(";"))
        self.assertEqual(len(data["profiles"]), 5)
        for age in ("儿童", "少年", "青年", "中年", "长者"):
            self.assertEqual({v["sex"] for v in data["voices"] if v["age"] == age}, {"男", "女"})

    def test_portable_guides_in_memory(self):
        # Exercise the real writer with just the guides and referenced assets.
        files = {key: ROOT / "docs" / name for key, name in build.GUIDES.items()}
        for key, path in list(files.items()):
            for link in local_links(build.offline_guide(path).decode("utf-8")):
                name = posixpath.normpath(posixpath.join("教程", link))
                self.assertFalse(name.startswith(("../", "/")), name)
                if name not in build.GUIDES:
                    self.assertIn(name.split("/")[0], {"ui", "licenses", "教程", "工作台.html"})
                    self.assertTrue((build.APP / name).is_file(), f"{key} -> {link}")
                    files[name] = build.APP / name
        buffer = io.BytesIO()
        with redirect_stdout(io.StringIO()):
            build.package(buffer, build.APP, files, {})
        with zipfile.ZipFile(buffer) as archive:
            prefix = build.APP.name + "/"
            self.assertEqual(archive.read(prefix + build.BRIDGE), build.EMPTY_BRIDGE)
            for key in build.GUIDES:
                data = archive.read(prefix + key)
                self.assertNotIn(b"\r", data)
                for link in local_links(data.decode("utf-8")):
                    dest = posixpath.normpath(posixpath.join(prefix + "教程", link))
                    self.assertIn(dest, archive.namelist(), key)


if __name__ == "__main__":
    unittest.main()
