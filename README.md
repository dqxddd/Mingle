# Mingle · 从长视频里，找到值得留下的那句话

Mingle 是一款面向访谈、播客和长视频的本地剪辑工作台。导入一段素材，写下你想找的内容，听一听候选原声，再决定从哪句话剪到哪句话。

> 例如，采访里聊到了创业。试试输入「找 2 段关于创业的原声，每段 30 秒以内」。本地模式按转写原文和关键词匹配，**不需要 API Key**。如果没有结果，换成说话人用过的词。

## 能做什么

- **转写和选段**：用 faster-whisper 在本机识别语音，生成带时间戳的候选片段。支持 MP4、MOV、MP3、M4A、WAV、AAC。
- **试听和剪辑**：查看波形与原文，调整片段边界，收藏、重访并导出片段。ZIP 包含片段、SRT 字幕和选段说明。
- **可选联网功能**：公开链接导入、热点浏览；使用自己的百炼账号后，可启用语义选段、播客文稿和语音合成。

## 在 Windows 上运行

准备 **64 位 Python 3.11** 和桌面浏览器。可以[下载源码 ZIP](https://github.com/dqxddd/Mingle/archive/refs/heads/main.zip) 并解压，也可以用 Git 克隆：

```powershell
git clone https://github.com/dqxddd/Mingle.git
cd Mingle
```

在项目根目录打开 PowerShell：

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

浏览器会自动打开。保持终端运行，结束时按 `Ctrl+C`。默认只监听 `127.0.0.1:18231`，端口被占用时会换一个。请从启动器打开页面，直接输入地址不会获得写操作所需的会话令牌。

首次转写需要下载 `small` 模型。也可以提前将完整的 **faster-whisper / CTranslate2 格式**模型目录放到 `models/small/`，其中应有 `model.bin` 和配套配置、词表等文件。FFmpeg 由 `imageio-ffmpeg` 提供。默认使用 CPU；已配好 CUDA 运行库的用户可以在启动前设置 `$env:MINGLE_DEVICE = 'cuda'`，报缺少 DLL 时切回 `cpu`。

### 可选：用自己的百炼 Key

```powershell
.\.venv\Scripts\python.exe run.py --cloud
```

在终端的隐藏输入提示中输入自己的 Key，不要把 Key 写进命令、源码、截图或 Issue。也支持由外部密钥管理器注入 `DASHSCOPE_API_KEY`。只有加了 `--cloud` 才会启用；退出后普通启动恢复本地模式。云端请求可能产生费用。

| 操作 | 数据去向 |
| --- | --- |
| 导入本地素材、转写、原文匹配、剪辑与导出 | 音视频及工作记录在本机处理；首次下载模型需要联网 |
| 启动工作台、刷新热榜、搜索或解析公开链接 | 热榜服务、搜索或对应媒体站点可能收到网络请求。遇到登录限制请改用本地素材，不读取个人浏览器 Cookies |
| `--cloud` 下的语义选段 | 向百炼发送分批转写原文、句号、时间戳和剪辑要求，不发送原始音视频文件 |
| 云端播客 | 向百炼发送所选标题、来源、摘要及配音文稿 |

默认关闭云端模型不等同于整个软件断网。工作台只适用于受信任的个人电脑，**不要直接部署到公网或共享服务器**。隐私边界和提交前检查见 [SECURITY.md](SECURITY.md)。

## 开发与验证

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tools\check_public.py
```

第二条命令在 Git 仓库中检查索引（包括已跟踪文件和已暂存改动）。测试使用合成音频及模拟数据，不需要百炼凭据或语音模型。

- `run.py` / `desktop.py`：浏览器入口、回环服务与会话管理。
- `api.py` / `core/`：FastAPI、FFmpeg、语音识别、缓存及 SQLite 存储。
- `rebuild/`：工作台与剪辑室前端，以及选段、排序逻辑。
- `MingleWindow.cs` / `Mingle.manifest`：可选 Windows 桌面宿主源码，需自行准备 WebView2 SDK、运行时及加载器。浏览器版无需编译宿主。原生窗口的另存为与文件定位功能不完全等同于浏览器下载。

仓库不包含发行版 EXE、第三方 DLL、模型权重、账号或个人素材。部分界面内置演示条目，用于说明交互，不是用户的真实历史记录。

## 开源协议

Mingle 源代码使用 [MIT License](LICENSE)。第三方依赖和模型分别遵循各自的许可协议。
