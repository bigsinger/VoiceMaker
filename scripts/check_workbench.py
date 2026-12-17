"""Live Windows checks with isolated outputs and only the bundled demo voice."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "声屿工作台"
TEXT = "清晨，海面上升起一层薄雾。"
CASES = {"B": 2, "A": 2, "A2": 3, "C": 2, "C2": 4, "V": 2, "V0": 2, "H": 5}


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def stage(base):
    # Never open the real session, history, voiceprints or local output folder.
    app = base / APP.name
    app.mkdir()
    for name in ("启动声屿.exe", "工作台.html"):
        shutil.copyfile(APP / name, app / name)
    for name in ("ui", "core"):
        shutil.copytree(APP / name, app / name,
                        ignore=shutil.ignore_patterns("bridge.*", "__pycache__"))
    for name in ("runtime", "tools", "models"):
        shutil.copytree(APP / name, app / name, copy_function=os.link,
                        ignore=shutil.ignore_patterns("*.part", "__pycache__"))
    return app


class Session:
    def __init__(self, app):
        self.app = app
        self.bridge = app / "ui/bridge.js"

    def __enter__(self):
        subprocess.run([self.app / "启动声屿.exe", "--headless"], check=True, cwd=self.app)
        for _ in range(300):
            time.sleep(.2)
            if self.bridge.exists():
                value = self.bridge.read_text("utf-8").removeprefix("window.localEngine=").removesuffix(";")
                if value.startswith("{"):
                    self.cfg = json.loads(value)
                    return self
        raise RuntimeError("启动失败 " + (self.app / "work.log").read_text("utf-8")[-500:])

    def call(self, route, data=None, *, raw=False, expected=200):
        client = http.client.HTTPConnection("127.0.0.1", self.cfg["port"], timeout=90)
        try:
            if data is None:
                client.request("GET", route)
            else:
                body = data if isinstance(data, bytes) else json.dumps(data).encode()
                client.request("POST", route, body, {"X-Session": self.cfg["key"]})
            response = client.getresponse()
            result = response.read()
            require(response.status == expected, f"{route} {response.status} {result[:200]!r}")
            return result if raw else json.loads(result)
        finally:
            client.close()

    def __exit__(self, *_):
        self.call("/shutdown", {})
        for _ in range(100):
            time.sleep(.1)
            if self.bridge.read_bytes() == b"window.localEngine=null;":
                return
        raise RuntimeError("会话未清理")

    def generate(self, config, cancel=False, keep_after=None):
        job = self.call("/start", config)
        if cancel:
            self.call("/cancel", job)
        for _ in range(4200):
            status = self.call("/status", job)
            if status["state"] != "running":
                break
            if keep_after and status.get("round", 0) >= keep_after and not status.get("keeping"):
                # Complete the in-flight take. The job may already have passed.
                if status["progress"] < 96:
                    self.call("/keep", job)
                keep_after = None
            time.sleep(.5)
        else:
            self.call("/cancel", job)
            raise RuntimeError("任务超时")
        require(status["state"] == ("cancelled" if cancel else "done"), status["msg"])
        if cancel:
            return
        record = status["result"]
        require(record["duration"] > .5 and record["parts"], "生成了空音频")
        require(all(p["heard"] for p in record["parts"]), "转写为空")
        fmt = config.get("format", "mp3")
        expected = {"wav", "mp3"} if fmt == "both" else {fmt}
        expected.add("json")
        if config.get("subtitles"):
            expected.add("srt")
        require(set(record["exports"]) == expected, "导出列表与设置不符")
        for ext, name in (("wav", "成品.wav"), ("mp3", "成品.mp3"), ("flac", "成品.flac"),
                          ("srt", "字幕.srt"), ("json", "记录.json")):
            if ext not in expected:
                require(not (Path(status["path"]) / name).exists(), "不应导出 " + name)
                self.call("/read", dict(**job, ext=ext), expected=400)
                continue
            data = self.call("/read", dict(**job, ext=ext), raw=True)
            path = Path(status["path"]) / name
            require(path.is_relative_to(self.app.parent) and len(data) > 10 and data == path.read_bytes(), name)
            if ext == "wav":
                require(data.startswith(b"RIFF") and b"WAVE" in data[:16], "WAV 头部错误")
            if ext == "flac":
                require(data.startswith(b"fLaC"), "FLAC 头部错误")
            if ext == "mp3":
                require(data.startswith(b"ID3"), "MP3 头部错误")
            if ext == "srt":
                require(record["parts"][0]["text"] in data.decode("utf-8-sig"), "字幕不匹配")
        require(self.call("/log", job)["state"] == "done", "任务日志状态错误")
        require(any(r["id"] == job["id"] and r["available"] for r in self.call("/history", {})),
                "历史中未找到成品")
        if config["ids"] and record["config"]["fidelity"]:
            report = self.call("/analysis", job)
            require(report["hasRef"] and report["report"] is not None, "声线分析不完整")
        print(record["config"]["model"], record["config"]["device"], record["duration"],
              [p["heard"] for p in record["parts"]], flush=True)
        return record


def exercise(s, cases):
    system = s.call("/system", {})
    require(Path(system["output"]) == s.app / "作品", "生成目录不在隔离目录中")
    print("声屿", system["version"], system["gpu"], system["free"], "GiB free", flush=True)
    for route in ["/", "/ui/theme.css", "/ui/coast.svg", "/ui/studio.js", "/ui/profiles.js",
                  "/ui/guide.js", "/ui/library.js", "/ui/demo.wav",
                  *["/ui/voices/" + f.name for f in (s.app / "ui/voices").glob("*.wav")]]:
        require(len(s.call(route, raw=True)) > 0, route)
    demo = (s.app / "ui/demo.wav").read_bytes()
    clip = s.call("/upload", demo)["id"]
    # Exercise the study library in isolation using the bundled synthetic demo.
    data = (s.app / "ui/profiles.js").read_text("utf-8-sig").strip()
    key = json.loads(data.removeprefix("window.studioData=").removesuffix(";"))["studies"][0]["id"]
    require(system["studies"] == {}, "隔离环境不应包含本机样音")
    s.call("/study", {"key": key}, expected=400)
    s.call("/importstudy", {"key": "../demo", "id": clip}, expected=400)
    imported = s.call("/importstudy", {"key": key, "id": clip})
    s.call("/importstudy", {"key": key, "id": clip}, expected=400)
    require(s.call("/system", {})["studies"] == {key: imported["dur"]}, "学习样音时长不一致")
    require(s.call("/study", {"key": key}, raw=True).startswith(b"RIFF"), "无法试听学习样音")
    s.call("/ui/voices/" + key + ".wav", expected=404)
    s.call("/removestudy", {"key": key})
    s.call("/study", {"key": key}, expected=400)
    s.call("/start", {"ids": [key]}, expected=400)
    s.call("/drop", {"ids": [clip]})
    require(not (s.app / "work" / (clip + ".src")).exists(), "移除音频失败")
    s.call("/setdir", {"path": str(s.app / "models")}, expected=400)
    target = s.app.parent / "测试导出"
    s.call("/setdir", {"path": str(target)})
    require(Path(s.call("/system", {})["output"]) == target, "切换目录失败")
    baseline = dict(engine="B", ids=["demo"], text=TEXT, takes=1, seed=3712, steps=16, level=2)
    s.generate(baseline, cancel=True)
    unlimited = dict(baseline, level=4, steps=32)
    del unlimited["takes"]
    require(s.call("/estimate", unlimited)["untilTarget"], "原声优先应默认持续复核")
    for change in (dict(takes=1), dict(fidelity=False), dict(engine="V", ids=[], count=0)):
        require(not s.call("/estimate", dict(unlimited, **change))["untilTarget"], "错误进入持续复核")
    s.call("/keep", {"id": "invalid"}, expected=400)
    failures = []
    for key in cases:
        cfg = dict(baseline, engine=key[0], level=CASES[key], title="自检 " + key)
        print("测试", key, flush=True)
        if key == "C":
            cfg.update(format="flac", priority="original")
        if key == "V0":
            cfg.update(ids=[], gender="f", format="wav")
        if key == "B":
            cfg.update(format="both", subtitles=True, text=TEXT + "\n\n晚安，愿你有个好梦。", ids=[s.call("/upload", demo)["id"]])
        try:
            estimate = s.call("/estimate", cfg)
            require(estimate["seconds"] > 0, "预计用时异常")
            record = s.generate(cfg)
            if key == "B":
                require(len(record["parts"]) == 2, "分段错误")
                job = {"id": record["id"]}
                score = s.call("/similarity", job)
                require(len(score["parts"]) == 2, "分段声线分析失败")
                original = target / job["id"] / "成品.wav"
                digest = hashlib.sha256(original.read_bytes()).digest()
                new = s.generate(dict(cfg, mode="redo", previous=job["id"], index=1, seed=3720))
                require(new["parts"][0]["seed"] == record["parts"][0]["seed"] and
                        hashlib.sha256(original.read_bytes()).digest() == digest, "重做修改了原件或未选段")
                require(not record["config"]["untilTarget"], "候选上限未生效")
                test = s.generate(unlimited, keep_after=2)
                fast = s.generate(dict(unlimited, priority="speed", previous=test["id"], mode="redo",
                                       index=0, format="flac", subtitles=True))
                require(fast["config"]["steps"] <= 16 and fast["metrics"]["callCount"] == 1,
                        "速度优先未按单候选运行")
                require(s.call("/similarity", {"id": fast["id"]})["format"] == "flac", "FLAC 分析失败")
                goal = test["voiceGoal"]
                proof = s.call("/similarity", {"id": test["id"]})
                require(test["voiceScore"] == proof["score"], "复测与最终记录不符")
                passed = all(p["score"] is not None and p["score"] >= 90 for p in proof["parts"])
                require(goal["reached"] == passed, "达标状态错误")
                require((passed or goal["rounds"] >= 2) and goal["reason"] in ("reached", "kept"),
                        "低分时未按设置重试或保留最佳")
                print("持续优化", goal["rounds"], "轮", proof["score"], goal["reason"], flush=True)
        except (RuntimeError, OSError, KeyError) as exc:
            print("失败", key, exc, flush=True)
            failures.append(key)
    s.call("/setdir", {"path": ""})
    require(not failures, "未通过 " + ", ".join(failures))


def main():
    parser = argparse.ArgumentParser(description="隔离自检，默认覆盖全部引擎及大小模型")
    parser.add_argument("--cases", nargs="+", choices=list(CASES), default=list(CASES))
    args = parser.parse_args()
    cache = ROOT / ".setup-cache"
    cache.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=cache) as folder:
        app = stage(Path(folder))
        with Session(app) as s:
            exercise(s, args.cases)
        require(not list((app / "work").glob("*.src")), "导入素材未清理")
        print("自检通过，已关闭引擎。")


if __name__ == "__main__":
    main()
