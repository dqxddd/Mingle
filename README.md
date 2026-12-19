<p align="center"><strong>简体中文</strong> · <a href="README.en.md">English</a></p>

![Mingle｜时间里，藏着什么？一小时里，找到那一分钟。](assets/banner.png)

<h1 align="center">Mingle · 从长视频里找到值得留下的那句话</h1>
<p align="center">给访谈、播客和长视频创作者的本地剪辑工作台。用原文找片段，听上下文，再决定从哪里剪。</p>
<p align="center"><a href="https://github.com/dqxddd/Mingle/releases/download/v1.0.0/Mingle-Setup-x64.exe"><img src="assets/download.svg" width="244" alt="下载 Windows x64 安装版"></a></p>
<p align="center"><a href="https://github.com/dqxddd/Mingle/releases/download/v1.0.0/Mingle-Portable-x64.zip">下载免安装版</a>　·　<a href="https://github.com/dqxddd/Mingle/releases/tag/v1.0.0">发布说明</a>　·　<a href="https://github.com/dqxddd/Mingle/releases/download/v1.0.0/SHA256SUMS.txt">SHA-256 校验</a>　·　<a href="LICENSE">MIT</a></p>

## 试着找一句结尾

一小时的采访，记得嘉宾说过「后来我才明白」，却记不清在第几分钟。导入素材，输入 **「找一段关于『明白』的原声，做结尾。」** 本地模式会在转写原文里匹配关键词，列出带时间码的候选片段。

![实机演示：导入《慢慢来》、输入剪辑要求、查看选段、拖动波形选区](assets/workflow.gif)

*演示使用《慢慢来》样片，已缩短等待时间。点击下方截图可查看细节。*

| 按原文选段 | 听上下文，调刀点 |
| :--- | :--- |
| [![带时间码的候选和匹配理由](assets/result.png)](assets/result.png) | [![波形精剪与原文上下文](assets/editor.png)](assets/editor.png) |
| 确认匹配理由，试听或收藏不同版本。 | 拖动选区调整起止点，导出 MP4、M4A 或含 SRT 的 ZIP。 |

## Windows 快速开始

| 下载 | 适合谁 | 怎么打开 |
| --- | --- | --- |
| [安装版 EXE](https://github.com/dqxddd/Mingle/releases/download/v1.0.0/Mingle-Setup-x64.exe) · 589 MiB | 经常使用，推荐 | 运行安装向导，从开始菜单启动 Mingle。 |
| [免安装版 ZIP](https://github.com/dqxddd/Mingle/releases/download/v1.0.0/Mingle-Portable-x64.zip) · 610 MiB | 先试用，或希望自行管理文件夹 | 完整解压到可写目录，双击 `Mingle.exe`，不要只提取 EXE。 |

两版面向 **Windows 10 / 11 x64**，自带 Python、FFmpeg 和 Whisper `small` 模型。无需开发环境，也无需 API Key。可导入 MP4、MOV、MP3、M4A、WAV、AAC。默认使用 CPU，本地转写速度取决于电脑性能。

- 初次运行：选择「新建提取任务」，导入本机文件，写一句要求，点击「开始提取」。没匹配到？试试说话人用过的原词。
- 安装包和桌面程序未做代码签名。请从本仓库下载，并用 `Get-FileHash .\Mingle-Setup-x64.exe -Algorithm SHA256` 对照[校验文件](https://github.com/dqxddd/Mingle/releases/download/v1.0.0/SHA256SUMS.txt)。如提示缺少组件，请安装微软 WebView2 Runtime 或 Visual C++ x64 运行库。
- 使用过的目录会产生素材和历史记录。升级或卸载前备份 `.local/`、`media/`、`output/` 及导出作品。不要把整个使用目录发给他人。

## 本地与百炼，自己选

| 功能 | 默认本地模式 | 启用个人百炼 Key 后 |
| --- | --- | --- |
| 语音转写、波形、剪辑和导出 | 本机处理 | 仍在本机处理 |
| 选段 | 原文关键词与用途排序 | 转写文本、时间码和剪辑要求发送给百炼做语义选段 |
| 播客文稿和语音合成 | 不调用模型 | 发送标题、来源、摘要及配音文稿，可能产生费用 |

点击左上角 **Mingle → 模型设置**，输入自己的百炼 Key 并启用。首次实际请求时才验证密钥。可随时「切回本地并清除」；已经发出的请求不会中止。Mingle 不将 Key 写入配置文件，退出程序后需重新输入。

**默认关闭云端模型不等于完全断网。** 首页热榜、在线搜索和公开链接导入会请求第三方服务。遇到登录限制请使用本地文件，不需要导出浏览器 Cookies。仅在可信个人电脑运行，不要将本机服务暴露到公网。参见 [安全说明](SECURITY.md)。

<details>
<summary><strong>从源码运行与开发</strong> · Python 3.11</summary>

在 Windows PowerShell 中执行：

```powershell
git clone https://github.com/dqxddd/Mingle.git
cd Mingle
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

保持终端运行，使用自动打开的浏览器页面。`Ctrl+C` 停止。默认只监听 `127.0.0.1:18231`，端口被占用会自动更换。源码版首次转写需下载模型，或提前将完整的 faster-whisper / CTranslate2 格式模型放入 `models/small/`。已配好 CUDA 运行库时可设置 `$env:MINGLE_DEVICE = 'cuda'`，缺少 DLL 时切回 `cpu`。

命令行也可用 `run.py --cloud`，通过隐藏输入或外部密钥管理器提供 `DASHSCOPE_API_KEY`。不要把密钥写进源码、命令、截图或 Issue。

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tools\check_public.py
```

`core/` 负责媒体处理、转写和存储；`rebuild/` 包含工作台与选段逻辑；`api.py` 提供本地接口。浏览器版无需编译桌面宿主。见 [Windows 打包说明](packaging/README.md)。

</details>

## 接下来想做什么

- [x] Windows 安装版与免安装版、内置本地模型、图形化密钥设置
- [ ] 长素材转写进度和剩余时间预估
- [ ] 导出预设与更多字幕样式

有想法或遇到问题？[提交反馈](https://github.com/dqxddd/Mingle/issues)，请先移除私人素材与凭据。Mingle 源码采用 [MIT](LICENSE)，第三方依赖与模型遵循各自许可。
