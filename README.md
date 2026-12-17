# VoiceMaker · 声屿工作台

在 Windows x64 上把文稿合成为语音。使用内置示例或有权使用的录音，可逐段试听、比较多版、重做片段，导出 WAV、MP3、字幕及制作记录。完成首次准备后可以离线使用。

## 从 GitHub 开始

1. 将仓库克隆到可写的本地磁盘，完整安装建议预留 18 GB 空间。请使用支持大于 4 GB 文件的文件系统。

   ```powershell
   git clone https://github.com/bigsinger/VoiceMaker.git
   cd VoiceMaker
   ```

2. 双击根目录的 **首次准备.cmd**。脚本使用 Windows PowerShell、系统自带的 `tar.exe` 和 .NET Framework 4.x 编译器。它会在项目内准备 Python、推理工具、FFmpeg 和模型，无需全局安装 Python。网络中断后可重新运行。
3. 双击 **声屿工作台\启动声屿.exe**。在浏览器中选择「海边清晨」和一篇示例文稿，按 **Ctrl + Enter** 试听第一段。单独打开 HTML 只能编辑。

已安装 Python 3.10 或更高版本时，也可从仓库根目录运行 `python scripts/setup.py`。以下命令可按需单独执行。

| 目的 | PowerShell 命令 |
| --- | --- |
| 先试默认 B 方案，含 V 和共用资源 | `& '.\首次准备.cmd' --engine B` |
| 补全全部方案 | `& '.\首次准备.cmd'` |
| 仅拉取模型 | `python scripts/setup.py --models-only` |
| 仅安装运行环境 | `python scripts/setup.py --runtime-only` |
| 离线检查运行环境与全部模型 | `python scripts/setup.py --check` |
| 仅校验 B / V 模型 | `python scripts/setup.py --models-only --engine B --check` |

## 模型和依赖

完整模型约 14.80 GB，共 10 个文件。只安装 B / V 时，模型约 1.21 GB。指定 `--engine A`、`B`、`C`、`H` 或 `V` 可分次补齐，界面中需选择已安装的方案。

| 方案 | 下载来源 |
| --- | --- |
| A · VoxCPM、C · Qwen3-TTS、H · Higgs TTS 3 | [audio.cpp GGUF](https://huggingface.co/audio-cpp/audio.cpp-gguf) |
| B / V · OmniVoice | [OmniVoice GGUF](https://huggingface.co/Serveurperso/OmniVoice-GGUF) |
| 共用转写及声线分析 | [SenseVoice](https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17)、[CAM++](https://huggingface.co/csukuangfj/speaker-embedding-models) |

[下载脚本](scripts/setup.py) 固定模型版本和文件大小，依据 [models.sha256](声屿工作台/models.sha256) 验证内容。已有正确文件会跳过，下载中断会保留 `.part`，校验通过后才替换目标文件。已有离线副本时可先复制到 `声屿工作台\models\`。需要镜像时可在 PowerShell 设置 `$env:HF_ENDPOINT` 为兼容 Hugging Face 的可信站点地址，校验规则保持不变。

运行依赖来自 [Windows 下载清单](scripts/windows-runtime.json)，首次下载约 560 MB。脚本从安装包提取所需组件，在本机编译 C# 启动器和文件夹选择器。初始化成功后可以清理根目录的 `.setup-cache`。程序使用的 `runtime`、`tools`、`models` 必须保留。

## 开发和资料

- [声屿工作台](声屿工作台/) 内的 [core](声屿工作台/core/) 包含本地服务、推理调度与启动器源码，[ui](声屿工作台/ui/) 包含界面、预设及示例。作品、本机数据、会话和临时文件均留在本地。
- [声屿开发](声屿开发/) 保留早期交互原型、测试与旧版构建脚本。部分脚本依赖早期目录或历史测试数据。当前初始化统一使用 `scripts/setup.py`，打包使用 [发布工具](publish/使用说明.md)。完整准备后运行 `& '.\publish\一键打包.cmd' --check` 只检查清单。
- 参阅 [从一段人声到一期播客](声屿工作台/教程/从一段人声到一期播客.md)、[技术与组件](声屿工作台/教程/技术与组件.md) 和 [声音与文稿来源](声屿工作台/教程/声音与文稿来源.md)。各组件与模型适用各自许可，使用或发布前请核对授权和署名要求，明确标注 AI 合成。

Derived from Higgs TTS 3, licensed from Boson AI USA, Inc. 详见 [Higgs 许可](声屿工作台/licenses/Higgs-LICENSE.txt) 和 [NOTICE](声屿工作台/licenses/NOTICE)。
