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
        self.assertEqual({v["sex"] for v in data["voices"]}, {"男", "女"})
        self.assertTrue({"儿童", "青年", "中年", "长者"} <= {v["age"] for v in data["voices"]})

    def test_journey_dialogue_and_retired_voices(self):
        ui = build.APP / "ui"
        config = (ui / "profiles.js").read_text("utf-8-sig").strip()
        voices = json.loads(config.removeprefix("window.studioData=").removesuffix(";"))["voices"]
        retired = set("少年闰土 林黛玉 李白 花木兰 苏轼 刘姥姥 祝英台 诸葛亮 李清照 佘太君 姜子牙 王维 王昭君".split())
        self.assertFalse(retired & {v["name"] for v in voices})
        self.assertEqual({p.stem for p in (ui / "voices").glob("*.wav")},
                         {v["id"] for v in voices} - {"demo"})
        dialogue = [v for v in voices if v.get("series") == "86版西游记"]
        self.assertEqual([v["name"] for v in voices[:3]], ["猪八戒", "唐僧", "如来"])
        self.assertCountEqual([v["name"] for v in dialogue], ["猪八戒", "唐僧", "如来", "孙悟空", "红孩儿", "哪吒"])
        for v in dialogue:
            with self.subTest(role=v["name"]):
                url = urlsplit(v["sourceUrl"])
                self.assertEqual((url.scheme, url.hostname), ("https", "tv.cctv.com"))
                self.assertNotIn("url", v)  # Reserved for local study imports.
                self.assertTrue(v["source"] and v["transcript"])
                start, end = (int(t[:2]) * 60 + float(t[3:]) for t in v["span"].split("–"))
                self.assertAlmostEqual(end - start, v["dur"], places=2)
                self.assertTrue(1.65 <= v["dur"] <= 6)
                with wave.open(str(ui / "voices" / (v["id"] + ".wav"))) as f:
                    self.assertEqual((f.getnchannels(), f.getsampwidth(), f.getframerate()), (1, 2, 24000))
                    self.assertAlmostEqual(f.getnframes() / f.getframerate(), v["dur"], places=2)

    def test_dialect_references(self):
        ui = build.APP / "ui"
        cfg = (ui / "profiles.js").read_text("utf-8-sig").strip()
        data = json.loads(cfg.removeprefix("window.studioData=").removesuffix(";"))
        dialects = [v for v in data["voices"] if v.get("dialect")]
        self.assertCountEqual([v["name"] for v in dialects],
                              "北京话 天津话 河南话 东北话 四川话 广东话 上海话 山西话".split())
        for v in dialects:
            with self.subTest(dialect=v["name"]):
                self.assertTrue(v["transcript"] and v["example"] and v["example"] != v["transcript"])
                self.assertNotIn("url", v)
                self.assertLessEqual(v["dur"], min(p["sec"] for p in data["profiles"]))
                with wave.open(str(ui / "voices" / (v["id"] + ".wav"))) as f:
                    self.assertEqual((f.getnchannels(), f.getsampwidth(), f.getframerate()), (1, 2, 24000))
                    self.assertAlmostEqual(f.getnframes() / f.getframerate(), v["dur"], places=2)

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
