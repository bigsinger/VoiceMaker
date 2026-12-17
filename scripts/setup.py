"""Prepare a VoiceMaker checkout using only the Python standard library."""
import argparse
import hashlib
import http.client
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.request import Request, urlopen

# The portable interpreter uses python311._pth and omits the script directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_runtime import prepare_runtime

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "声屿工作台"
HF = os.getenv("HF_ENDPOINT", "https://huggingface.co").rstrip("/")
AUDIO = "audio-cpp/audio.cpp-gguf/resolve/6cfb9fb92f11caa4c99665eff95f9ed44daad818"
OMNI = "Serveurperso/OmniVoice-GGUF/resolve/017094167b5c9ed565a5076ac9b3b93c5ecf5c73"
ASR = "csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/resolve/2365baeacb507f821a0c8120fcee3d484dba7a07"
SPEAKER = "csukuangfj/speaker-embedding-models/resolve/7829dca2f727a909e19d85983779c16db91a8f98"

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


def transfer(url, part, size):
    start = part.stat().st_size if part.exists() else 0
    if start == size:
        return
    headers = {"Range": f"bytes={start}-"} if 0 < start < size else {}
    with urlopen(Request(url, headers=headers), timeout=120) as response:
        if response.status == 206:
            expected = f"bytes {start}-{size-1}/{size}"
            if response.headers.get("Content-Range") != expected:
                raise OSError("服务器返回了错误的续传范围")
        elif response.status == 200:
            start = 0  # A server may ignore Range and send the entire file.
        else:
            raise OSError(f"下载失败 HTTP {response.status}")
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


def fetch(path, url, size, digest, check=False):
    if matches(path, size, digest):
        print("已校验", path.name, flush=True)
        return
    if check:
        raise ValueError(f"缺失或 SHA-256 不符 {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    print(f"下载 {path.name} ({size / 1e6:.1f} MB)", flush=True)
    for attempt in range(3):
        try:
            transfer(url, part, size)
            if not matches(part, size, digest):
                part.unlink()
                raise OSError("SHA-256 校验失败，已丢弃本次下载")
            part.replace(path)
            return
        except (OSError, http.client.HTTPException) as exc:
            if attempt == 2:
                raise OSError(f"{path.name} 下载失败，请重新运行以续传。{exc}") from exc
            print(f"  {exc}，正在重试…", flush=True)
            time.sleep(2 ** attempt)


def main():
    parser = argparse.ArgumentParser(description="下载并校验声屿工作台的依赖和模型")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--models-only", action="store_true", help="仅准备模型")
    mode.add_argument("--runtime-only", action="store_true", help="仅准备 Windows 运行环境")
    parser.add_argument("--engine", choices=list("ABCHV"), type=str.upper, help="只下载指定方案和共用模型")
    parser.add_argument("--check", action="store_true", help="仅离线检查，不下载")
    args = parser.parse_args()
    if args.runtime_only and args.engine:
        parser.error("--runtime-only 不能和 --engine 同用")
    if not args.models_only:
        prepare_runtime(APP, ROOT / ".setup-cache", fetch, args.check)
    if not args.runtime_only:
        hashes = model_hashes()
        for name, (engines, size, source) in MODELS.items():
            if not args.engine or args.engine in engines:
                fetch(APP / "models" / name, f"{HF}/{source}/{name}", size, hashes[name], args.check)
    print("所选资源检查完成。" if args.check else "所选资源已就绪。")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("已取消，重新运行可以继续。")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
