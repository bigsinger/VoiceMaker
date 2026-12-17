"""Rebuild the Windows x64 runtime from pinned, checksummed upstream archives."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

MANIFEST = Path(__file__).with_name("windows-runtime.json")
REQUIRED = (
    "启动声屿.exe", "tools/选取目录.exe", "tools/ffmpeg.exe",
    "tools/audio/audiocpp_cli.exe", "tools/audio/ggml-vulkan.dll",
    "tools/omni/omnivoice-tts-windows-x86_64.exe", "tools/omni/ggml-vulkan.dll",
    "tools/omni_cpu/omnivoice-tts-windows-x86_64.exe",
    "runtime/python.exe", "runtime/pythonw.exe", "runtime/python311._pth",
    "runtime/Lib/zipfile.py", "runtime/Lib/sherpa_onnx/lib/onnxruntime.dll",
)


def unpack_python(archives, runtime):
    # Match the portable layout used by the launcher and release checker.
    omit = {"site-packages", "test", "tests", "tkinter", "idlelib", "venv",
            "turtledemo", "ensurepip", "distutils", "lib2to3", "__pycache__"}
    with tarfile.open(archives["python"], "r|gz") as tar:
        for member in tar:
            if not member.isfile():
                continue
            rel = Path(member.name).relative_to("python")
            if ".." in rel.parts or omit.intersection(rel.parts) or rel.suffix in {".pyc", ".lib"}:
                continue
            if len(rel.parts) > 1 and rel.parts[0] not in {"DLLs", "Lib"}:
                continue
            dst = runtime / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, dst.open("wb") as out:
                shutil.copyfileobj(src, out)
    for archive in archives.values():
        if archive.suffix != ".whl":
            continue
        with zipfile.ZipFile(archive) as wheel:
            for name in wheel.namelist():
                parts = Path(name).parts
                if parts[0].endswith(".data") or "tests" in parts or name.endswith(".lib"):
                    continue
                wheel.extract(name, runtime / "Lib")
    (runtime / "python311._pth").write_text(".\nLib\nDLLs\n../core\n", encoding="ascii")


def unpack_tools(archives, temp, tools):
    with zipfile.ZipFile(archives["audio"]) as audio:
        for name in audio.namelist():
            if "/" not in name and (name.endswith(".dll") or name in {"audiocpp_cli.exe", "LICENSE"}):
                audio.extract(name, tools / "audio")
    with zipfile.ZipFile(archives["ffmpeg"]) as ffmpeg:
        for source, target in [("bin/ffmpeg.exe", "ffmpeg.exe"), ("LICENSE", "FFmpeg-LICENSE.txt"),
                               ("README.txt", "FFmpeg-README.txt")]:
            with ffmpeg.open("ffmpeg-9.1-full_build/" + source) as src, (tools / target).open("wb") as out:
                shutil.copyfileobj(src, out)

    # Extract the CLI from the NSIS payload. Neither installer is launched.
    def extract(exe, archive, destination, *names):
        subprocess.run([exe, "e", "-y", "-o" + str(destination), archive, *names],
                       check=True, stdout=subprocess.DEVNULL)

    extract(archives["7zr"], archives["7zip"], temp, "7z.exe", "7z.dll")
    extract(temp / "7z.exe", archives["voice"], temp, r"$PLUGINSDIR\app-64.7z")
    extract(temp / "7z.exe", temp / "app-64.7z", tools / "omni",
            r"resources\bin\*", r"-x!resources\bin\tts-server*")
    shutil.copytree(tools / "omni", tools / "omni_cpu",
                    ignore=shutil.ignore_patterns("ggml-vulkan.dll", "checksums.sha256"))


def compile_launchers(app, stage):
    csc = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    for src, dst, target in [("Launcher.cs", "启动声屿.exe", "winexe"),
                             ("SelectFolder.cs", "tools/选取目录.exe", "exe")]:
        subprocess.run([csc, "/nologo", "/codepage:65001", "/optimize+", "/target:" + target,
                        "/reference:System.Windows.Forms.dll", "/out:" + str(stage / dst),
                        app / "core" / src], check=True)


def verify(app):
    missing = [name for name in REQUIRED if not (app / name).is_file()]
    if missing:
        raise ValueError("缺少运行文件 " + "、".join(missing))
    subprocess.run([app / "runtime/python.exe", "-B", "-c",
                    "import numpy, pypinyin, sherpa_onnx, typing_extensions"],
                   cwd=app, check=True)


def prepare_runtime(app, cache, fetch, check):
    if os.name != "nt":
        raise ValueError("运行环境需要 Windows x64，单独下载模型可用 --models-only。")
    if not check and not all((app / name).is_file() for name in REQUIRED):
        archives = {}
        for key, entry in json.loads(MANIFEST.read_text("utf-8")).items():
            path = cache / entry["url"].rsplit("/", 1)[1]
            fetch(path, entry["url"], entry["size"], entry["sha256"])
            archives[key] = path
        print("正在准备便携运行环境和启动器…", flush=True)
        with tempfile.TemporaryDirectory(dir=cache) as folder:
            temp = Path(folder)
            stage = temp / "app"
            tools = stage / "tools"
            runtime = stage / "runtime"
            unpack_python(archives, runtime)
            unpack_tools(archives, temp, tools)
            for dll in (tools / "omni").glob("*.dll"):
                if dll.name.startswith(("msvcp", "vcomp")):
                    shutil.copyfile(dll, runtime / dll.name)
            compile_launchers(app, stage)
            verify(stage)
            for path in stage.rglob("*.md"):
                path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n"))
            shutil.copytree(stage, app, dirs_exist_ok=True)
    if not check:
        bridge = app / "ui/bridge.js"
        if not bridge.exists():
            bridge.write_bytes(b"window.localEngine=null;")
    verify(app)
    print("Windows 运行环境检查通过。", flush=True)
