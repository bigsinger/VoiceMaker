"""Prepare a VoiceMaker checkout using only the Python standard library."""
import argparse
from functools import partial
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

# The portable interpreter uses python311._pth and omits the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_runtime import prepare_runtime

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "声屿工作台"
HF = "https://huggingface.co"
SOURCES = Path(__file__).with_name("download-sources.json")
AUDIO = "audio-cpp/audio.cpp-gguf/resolve/6cfb9fb92f11caa4c99665eff95f9ed44daad818"
OMNI = "Serveurperso/OmniVoice-GGUF/resolve/017094167b5c9ed565a5076ac9b3b93c5ecf5c73"
ASR = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/2365baeacb507f821a0c8120fcee3d484dba7a07"
SPEAKER = "csukuangfj/speaker-embedding-models/resolve/7829dca2f727a909e19d85983779c16db91a8f98"

# The two hubs use different repository names and commit IDs for the same bytes.
MODELSCOPE = {
    AUDIO: "audio-cpp/audio.cpp-gguf/resolve/5d1226bdba9175efd7682dc914a21cdbeb37f329",
    ASR: "WEAAEW/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/59ee0bceb05d61d4148341323e509db2899bd9a2",
}

# Local filename -> (engines, expected byte count, remote folder).
MODELS = {
    "tokens.txt": ("ABCHV", 315894, ASR),
    "3dspeaker_speech_campplus_sv_zh-cn_16k-common.onnx": ("ABCHV", 28281139, SPEAKER),
    "model.int8.onnx": ("ABCHV", 239233841, ASR),
    "omnivoice-base-Q8_0.gguf": ("BV", 656395008, OMNI),
    "omnivoice-tokenizer-Q8_0.gguf": ("BV", 288889600, OMNI),
    "voxcpm-0.5b-q8_0-audiovae-f16.gguf": ("A", 847888768, AUDIO + "/VoxCPM1-GGUF"),
    "voxcpm2-q8_0.gguf": ("A", 2955007488, AUDIO + "/VoxCPM2-GGUF"),
    "qwen3-tts-12hz-0.6b-base-q8_0.gguf": ("C", 1991217728, AUDIO + "/Qwen3-TTS-12Hz-0.6B-Base-GGUF"),
    "qwen3-tts-12hz-1.7b-base-q8_0_v2.gguf": ("C", 2695186240, AUDIO + "/Qwen3-TTS-12Hz-1.7B-Base-GGUF"),
    "higgs-audio-v3-tts-4b-q8_0.gguf": ("H", 5095359136, AUDIO + "/Higgs-Audio-v3-TTS-4B-GGUF"),
}


def load_mirrors():
    config = json.loads(SOURCES.read_text("utf-8-sig"))
    if not isinstance(config, dict) or not isinstance(config.get("enabled"), bool):
        raise ValueError("download-sources.json 的 enabled 必须为 true 或 false")
    if not config["enabled"]:
        return {}
    # Respect a user-selected HF endpoint ahead of the built-in model routes.
    if os.environ.get("HF_ENDPOINT"):
        config["huggingface"] = os.environ["HF_ENDPOINT"]
        config["modelscope"] = ""
    mirrors = {}
    for key in ("modelscope", "huggingface", "github", "pypi"):
        value = config.get(key, "")
        if value == "":
            continue
        parsed = urlsplit(value) if isinstance(value, str) else None
        if (not parsed or parsed.scheme != "https" or not parsed.hostname or
                parsed.username is not None or parsed.query or parsed.fragment):
            raise ValueError(f"请为 {key} 指定不含凭据、查询参数或片段的 HTTPS 镜像地址")
        mirrors[key] = value.rstrip("/")
    return mirrors


def download_urls(url, mirrors):
    """Resolve only known public origins. Always keep the pinned upstream URL."""
    urls = []
    if url.startswith(HF + "/"):
        path = url[len(HF) + 1:]
        if "modelscope" in mirrors:
            for repo, mirror_repo in MODELSCOPE.items():
                if path.startswith(repo + "/"):
                    urls.append(f"{mirrors['modelscope']}/{mirror_repo}{path[len(repo):]}")
                    break
        if "huggingface" in mirrors:
            urls.append(f"{mirrors['huggingface']}/{path}")
    elif url.startswith("https://github.com/") and "github" in mirrors:
        urls.append(f"{mirrors['github']}/{url}")
    elif url.startswith("https://files.pythonhosted.org/packages/") and "pypi" in mirrors:
        urls.append(mirrors["pypi"] + urlsplit(url).path)
    return list(dict.fromkeys([*urls, url]))


def model_hashes():
    hashes = {}
    for row in (APP / "models.sha256").read_text("utf-8-sig").splitlines():
        if row.strip():
            digest, name = row.split(maxsplit=1)
            if name in hashes or not re.fullmatch("[0-9a-f]{64}", digest):
                raise ValueError(f"模型校验清单无效 {name}")
            hashes[name] = digest
    if hashes.keys() != MODELS.keys():
        raise ValueError("models.sha256 和下载清单不一致，请同步更新。")
    return hashes


def matches(path, size, digest):
    if not path.is_file() or path.stat().st_size != size:
        return False
    h = hashlib.sha256()
    with path.open("rb") as src:
        while block := src.read(4 * 1024 * 1024):
            h.update(block)
    return h.hexdigest() == digest


def transfer(url, part, size, *, timeout=120):
    start = part.stat().st_size if part.exists() else 0
    if start == size:
        return
    headers = {"Range": f"bytes={start}-"} if 0 < start < size else {}
    with urlopen(Request(url, headers=headers), timeout=timeout) as response:
        if "text/html" in response.headers.get("Content-Type", "").lower():
            raise OSError("下载地址返回了网页")
        if response.status not in (200, 206):
            raise OSError(f"下载失败 HTTP {response.status}")
        length = response.headers.get("Content-Length")
        content_range = response.headers.get("Content-Range")
        if response.status == 200 and not content_range:
            start = 0  # A server may ignore Range and send the entire file.
        elif content_range != f"bytes {start}-{size-1}/{size}":
            raise OSError("服务器返回了错误的续传范围")
        elif response.status == 200 and start and length is None:
            # Some ModelScope files return 200 with a partial body. Require both headers.
            raise OSError("无法确认续传文件长度")
        if length is not None and length != str(size - start):
            raise OSError("下载文件长度与清单不符")
        if start:
            print(f"  从 {start / 1e6:.1f} MB 继续下载（{start / size:.1%}）", flush=True)
        with part.open("ab" if start else "wb") as out:
            last = time.monotonic()
            while data := response.read(1024 * 1024):
                if out.tell() + len(data) > size:
                    raise OSError("文件大于预期，请检查下载源")
                out.write(data)
                if time.monotonic() - last >= 5:
                    print(f"  {out.tell() / size:.1%}  {out.tell() / 1e6:.1f} / {size / 1e6:.1f} MB", flush=True)
                    last = time.monotonic()
            if out.tell() != size:
                raise OSError("下载未完成")


def fetch(path, url, size, digest, check=False, *, mirrors=None):
    if matches(path, size, digest):
        print("已校验", path.name, flush=True)
        return
    if check:
        raise ValueError(f"缺失或 SHA-256 不符 {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    print(f"下载 {path.name} ({size / 1e6:.1f} MB)", flush=True)
    sources = download_urls(url, mirrors or {})
    # Failing over is immediate. Keep an extra attempt for a clean restart
    # if a corrupt partial file is detected after completing it at the origin.
    attempts = sources + [url] * (2 if len(sources) == 1 else 1)
    for attempt, source in enumerate(attempts):
        print("  下载源", urlsplit(source).hostname, flush=True)
        try:
            transfer(source, part, size, timeout=120 if source == url else 30)
            if not matches(part, size, digest):
                part.unlink()
                raise OSError("SHA-256 校验失败，已丢弃本次下载")
            part.replace(path)
            return
        except (OSError, http.client.HTTPException) as exc:
            if attempt + 1 == len(attempts):
                raise OSError(f"{path.name} 下载失败，请重新运行以续传。{exc}") from exc
            if source != attempts[attempt + 1]:
                print(f"  {exc}，切换下载源…", flush=True)
            else:
                print(f"  {exc}，正在重试…", flush=True)
                time.sleep(2 ** attempt)


def main():
    parser = argparse.ArgumentParser(description="下载并校验声屿工作台的依赖和模型")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--models-only", action="store_true", help="仅准备模型")
    mode.add_argument("--runtime-only", action="store_true", help="仅准备 Windows 运行环境")
    parser.add_argument("--engine", choices=list("ABCHV"), type=str.upper, help="只下载指定方案和共用模型")
    parser.add_argument("--check", action="store_true", help="仅离线检查，不下载")
    parser.add_argument("--official", action="store_true", help="本次仅使用原始下载地址，忽略镜像设置")
    args = parser.parse_args()
    if args.runtime_only and args.engine:
        parser.error("--runtime-only 不能和 --engine 同用")
    mirrors = {} if args.official or args.check else load_mirrors()
    download = partial(fetch, mirrors=mirrors)
    if not args.models_only:
        prepare_runtime(APP, ROOT / ".setup-cache", download, args.check)
    if not args.runtime_only:
        hashes = model_hashes()
        for name, (engines, size, source) in MODELS.items():
            if not args.engine or args.engine in engines:
                download(APP / "models" / name, f"{HF}/{source}/{name}", size, hashes[name], args.check)
    print("所选资源检查完成。" if args.check else "所选资源已就绪。")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("已取消，重新运行可以继续。")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
