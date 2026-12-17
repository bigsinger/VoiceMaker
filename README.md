# VoiceMaker · 声屿工作台

在 Windows x64 上把文稿合成为语音。使用内置示例或有权使用的录音，可逐段试听、比较多版、重做片段，导出 WAV、MP3、字幕及制作记录。完成首次准备后可以离线使用。

## 开始使用

1. 从 GitHub 拉取唯一主分支 `main`。本机已有工程时直接进入仓库根目录。

   ```powershell
   git clone --single-branch --branch main https://github.com/bigsinger/VoiceMaker.git
   cd VoiceMaker
   ```

2. 双击 [首次准备.cmd](首次准备.cmd)。默认优先从镜像下载，失败后自动切换到备用源或原站。完整模型约 14.8 GB，建议预留 18 GB。想先体验默认的 B 方案，可运行 `& '.\首次准备.cmd' --engine B`，只需约 1.21 GB 模型，另需下载运行环境。
3. 双击 **声屿工作台\启动声屿.exe**，选「海边清晨」和一篇示例文稿，按 **Ctrl + Enter** 试听第一段。生成后可在「生成历史」里回听或导出。

如需只从原站下载，运行 `& '.\首次准备.cmd' --official`。更换或关闭镜像请参阅[下载源设置](docs/安装和模型管理.md#下载源设置)。

打开「示例声音库 → 学习样音 → 出处与练习」，可查看石班瑜、张艺、叶清、杨幂、宝木中阳的[节目出处和听辨提示](docs/声音与文稿来源.md#五组学习样音)。仓库和离线包提供五段独立制作的原创 AI 练习音。人物录音只在本机导入和保存。

[文档目录](docs/README.md) · [安装与模型](docs/安装和模型管理.md) · [制作教程](docs/从一段人声到一期播客.md) · [常见问题](docs/故障排查.md) · [开发与测试](docs/开发与测试.md) · [离线发布](docs/离线发布.md)

作品、声线和运行日志仅保存在本机。使用有权使用的声音，分享时请注明 AI 合成。各组件和模型适用各自的许可，详见[技术与组件](docs/技术与组件.md)和[声音与文稿来源](docs/声音与文稿来源.md)。

Derived from Higgs TTS 3, licensed from Boson AI USA, Inc. 详见 [Higgs 许可](声屿工作台/licenses/Higgs-LICENSE.txt) 和 [NOTICE](声屿工作台/licenses/NOTICE)。
