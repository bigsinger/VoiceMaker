"""Manual ZIP64 release of the neighboring portable Windows application."""
import argparse
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import time
import zipfile


PUBLISH = Path(__file__).resolve().parents[1]
APP = PUBLISH.parent / "声屿工作台"
DIST = PUBLISH / "dist"
ROOT_FILES = {"工作台.html", "启动声屿.exe", "先读我.txt", "models.sha256"}
SUBDIRS = ("core", "ui", "models", "runtime", "tools", "licenses", "教程")
GUIDES = {"教程/" + name: name for name in (
    "从一段人声到一期播客.md", "声音与文稿来源.md", "技术与组件.md", "设计原型.html",
)}
REQUIRED = ROOT_FILES | {
    "core/start.py", "core/server.py", "core/engine.py", "core/records.py", "core/fidelity.py", "core/outputs.py",
    "ui/studio.js", "ui/theme.css", "ui/demo.wav", "ui/guide.js", "ui/coast.svg",
    "ui/profiles.js", "ui/library.js", "教程/声音与文稿来源.md",
    "runtime/python.exe", "runtime/pythonw.exe", "runtime/python311.dll",
    "runtime/python311._pth", "runtime/Lib/zipfile.py",
    "tools/ffmpeg.exe", "tools/选取目录.exe", "tools/audio/audiocpp_cli.exe",
    "tools/omni/omnivoice-tts-windows-x86_64.exe",
    "tools/omni_cpu/omnivoice-tts-windows-x86_64.exe",
    "licenses/NOTICE", "licenses/Higgs-LICENSE.txt", "教程/从一段人声到一期播客.md",
}
BRIDGE = "ui/bridge.js"
EMPTY_BRIDGE = b"window.localEngine=null;"
BLOCK = 4 * 1024 * 1024


def regular(path):
    """Reject symbolic links, junctions and other redirected release paths."""
    attrs = path.lstat()
    if stat.S_ISLNK(attrs.st_mode) or (
        getattr(attrs, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"发布目录内存在链接或重解析点，请先检查 {path}")
    return attrs


def walk(folder):
    for f in sorted(folder.iterdir()):
        if (f.name.startswith((".", "~")) or f.name.casefold() in
                {"__pycache__", "thumbs.db", "desktop.ini", "本机数据", "作品", "work"}
                or f.suffix.lower() in {".pyc", ".pyo", ".log", ".tmp", ".bak", ".src", ".part"}):
            continue
        entry = regular(f)
        if stat.S_ISDIR(entry.st_mode):
            yield from walk(f)
        elif stat.S_ISREG(entry.st_mode):
            yield f


def inventory(app):
    regular(app)
    docs = app.parent / "docs"
    regular(docs)
    files = {name: app / name for name in ROOT_FILES}
    files.update({key: docs / name for key, name in GUIDES.items()})
    for f in files.values():
        regular(f)
    regular(app / "ui")
    config = app / "ui/profiles.js"
    regular(config)
    presets = json.loads(config.read_text("utf-8-sig").strip()
                         .removeprefix("window.studioData=").removesuffix(";"))
    ids = [row["id"] for row in presets["voices"]]
    if ("demo" not in ids or len(ids) != len(set(ids))
            or any(not re.fullmatch("[a-z][a-z0-9_-]*", k) for k in ids)):
        raise ValueError("请检查示例声音清单。")
    voices = {"ui/voices/" + k + ".wav" for k in ids if k != "demo"}
    for name in SUBDIRS:
        regular(app / name)
        for f in walk(app / name):
            key = f.relative_to(app).as_posix()
            if name == "教程" and not f.name.endswith("（AI合成）.mp3"):
                continue  # Older checkouts may still contain stale copies of the guides.
            if key.casefold() == BRIDGE:
                continue  # Never copy a live engine's local session key.
            if key.startswith("ui/voices/"):
                if key not in voices:
                    continue
            elif f.suffix.lower() in {".wav", ".mp3", ".m4a", ".ogg", ".flac", ".aac", ".silk", ".opus"}:
                if key != "ui/demo.wav" and not (name == "教程" and f.name.endswith("（AI合成）.mp3")):
                    continue
            files[key] = f
    missing = sorted(k for k in REQUIRED | voices | GUIDES.keys() if k not in files or not files[k].stat().st_size)
    if missing:
        raise ValueError("缺少必要文件或文件为空：" + "、".join(missing))
    if len({k.casefold() for k in files}) != len(files):
        raise ValueError("存在 Windows 下重名的文件。")
    version = re.match(r"声屿\s+(\d+(?:\.\d+)+)\b", files["先读我.txt"].read_text("utf-8-sig"))
    if not version:
        raise ValueError("无法从「先读我.txt」首行读取声屿版本号。")
    hashes = {}
    for line in files["models.sha256"].read_text("utf-8-sig").splitlines():
        if not line.strip():
            continue
        match = re.fullmatch(r"([a-fA-F0-9]{64})\s+(.+)", line)
        if not match or "models/" + match[2] in hashes:
            raise ValueError("models.sha256 格式有误或含重复项。")
        hashes["models/" + match[2]] = match[1].lower()
    actual = {k for k in files if k.startswith("models/")}
    if not hashes or hashes.keys() != actual:
        raise ValueError("模型与 models.sha256 不一致，请检查 " + "、".join(sorted(actual ^ hashes.keys())))
    return version[1], dict(sorted(files.items())), hashes


def offline_guide(path):
    """Resolve repository links from the tutorial directory inside the portable app."""
    text = path.read_text("utf-8")
    return text.replace("../声屿工作台/教程/", "").replace("../声屿工作台/", "../").encode("utf-8")


def stream(src, dest=None):
    digest = hashlib.sha256()
    while block := src.read(BLOCK):
        digest.update(block)
        if dest is not None:
            dest.write(block)
    return digest.hexdigest()


def package(path, app, files, hashes):
    prefix = app.name + "/"
    checks = {}
    with zipfile.ZipFile(path, "w", allowZip64=True, strict_timestamps=False) as z:
        for key, f in files.items():
            if key in hashes or f.stat().st_size > 32 * 1024**2:
                print("  写入", key)
            entry = zipfile.ZipInfo.from_file(f, prefix + key, strict_timestamps=False)
            if key not in hashes:
                entry.compress_type = zipfile.ZIP_DEFLATED
            source = io.BytesIO(offline_guide(f)) if key in GUIDES else f.open("rb")
            with source as src, z.open(entry, "w") as dest:
                checks[entry.filename] = stream(src, dest)
            if key in hashes and checks[entry.filename] != hashes[key]:
                raise ValueError(f"{key} 的 SHA-256 与模型清单不符。")
        z.writestr(prefix + BRIDGE, EMPTY_BRIDGE)
        checks[prefix + BRIDGE] = hashlib.sha256(EMPTY_BRIDGE).hexdigest()
        z.mkdir(prefix + "作品/")
    print("正在回读压缩包并逐项校验，请稍候……")
    with zipfile.ZipFile(path) as z:
        if z.namelist() != [*checks, prefix + "作品/"]:
            raise ValueError("压缩包条目与发布清单不一致。")
        for key, expected in checks.items():
            if key.removeprefix(prefix) in hashes:
                print("  校验", key)
            with z.open(key) as src:
                if stream(src) != expected:
                    raise ValueError(f"文件校验失败 {key}")


def run(build):
    started = time.monotonic()
    print("正在检查工作台文件……")
    version, files, hashes = inventory(APP)
    size = sum(f.stat().st_size for f in files.values())
    free = shutil.disk_usage(DIST if DIST.exists() else PUBLISH).free
    print(f"声屿 {version} · {len(hashes)} 项模型资源 · 共 {len(files)+2:,} 个归档条目")
    print(f"源文件 {size / 1e9:.2f} GB，磁盘可用 {free / 1e9:.2f} GB。")
    print("输出目录", DIST)
    if not build:
        print("清单检查完成，未创建压缩包。完整 SHA-256 校验在正式打包时执行。")
        return
    if free < size + 256 * 1024**2:
        raise ValueError(f"磁盘空间不足，请保留至少 {(size + 256 * 1024**2) / 1e9:.2f} GB。")
    DIST.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    final = DIST / f"声屿工作台-{version}-Windows-x64-离线绿色版-{stamp}.zip"
    if final.exists():
        raise FileExistsError(f"已存在同名文件，请稍后重试 {final}")
    with tempfile.NamedTemporaryFile(dir=DIST, prefix=final.stem + "-", suffix=".part", delete=False) as tmp:
        temp = Path(tmp.name)
    try:
        package(temp, APP, files, hashes)
        os.rename(temp, final)  # Same volume. Windows refuses to replace an existing file.
    finally:
        temp.unlink(missing_ok=True)
    print(f"打包、校验完成，文件大小 {final.stat().st_size / 1e9:.2f} GB，耗时 {time.monotonic()-started:.1f} 秒。")
    print(final)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="声屿离线包发布工具")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--check", action="store_true")
    try:
        run(parser.parse_args().build)
    except KeyboardInterrupt:
        sys.exit("已取消打包。")
    except (OSError, ValueError, zipfile.BadZipFile, RuntimeError) as exc:
        sys.exit(f"操作失败，未发布新包。{exc}")
