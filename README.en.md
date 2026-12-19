<p align="center"><a href="README.md">简体中文</a> · <strong>English</strong></p>

![Mingle — find the minute worth keeping](assets/banner.png)

<h1 align="center">Mingle · Find the line worth keeping</h1>
<p align="center">A local-first clip editor for interviews, podcasts and long videos. Search the spoken words, listen in context and fine-tune your cut.</p>
<p align="center"><a href="https://github.com/dqxddd/Mingle/releases/download/v1.0.0/Mingle-Setup-x64.exe"><img src="assets/download.svg" width="244" alt="Download the Windows x64 installer"></a></p>
<p align="center"><a href="https://github.com/dqxddd/Mingle/releases/download/v1.0.0/Mingle-Portable-x64.zip">Portable ZIP</a> · <a href="https://github.com/dqxddd/Mingle/releases/tag/v1.0.0">Release notes</a> · <a href="https://github.com/dqxddd/Mingle/releases/download/v1.0.0/SHA256SUMS.txt">SHA-256 checksums</a> · <a href="LICENSE">MIT</a></p>

## From a remembered phrase to a cut

Remember the guest saying “what I finally realized” but not when? Import your recording, type a phrase the speaker used and ask for a closing quote. Review the time-stamped matches, then listen to the surrounding lines before you trim.

![Recorded workflow: import a demo interview, search the transcript and trim a clip](assets/workflow.gif)

*Waiting time shortened. The application interface is currently in Simplified Chinese.*

| Review matches | Adjust the cut |
| :--- | :--- |
| [![Candidate clips and timestamps](assets/result.png)](assets/result.png) | [![Waveform and transcript editor](assets/editor.png)](assets/editor.png) |
| Compare excerpts, audition or save favorites. | Drag the waveform handles. Export MP4, M4A or a ZIP with SRT subtitles. |

## Windows quick start

- **[Installer · 589 MiB](https://github.com/dqxddd/Mingle/releases/download/v1.0.0/Mingle-Setup-x64.exe)** — run the wizard and launch Mingle from Start.
- **[Portable · 610 MiB](https://github.com/dqxddd/Mingle/releases/download/v1.0.0/Mingle-Portable-x64.zip)** — extract the entire folder to a writable location and open `Mingle.exe`.

Both packages target Windows 10/11 x64 and include Python, FFmpeg and the Whisper `small` model. No API key or development tools are required. Import MP4, MOV, MP3, M4A, WAV or AAC. CPU inference is the default. Click **新建提取任务** (new task), import a file, enter a phrase and choose **开始提取** (extract).

The installer and launcher are unsigned. Only download from this repository. Compare `Get-FileHash .\Mingle-Setup-x64.exe -Algorithm SHA256` to the [published checksums](https://github.com/dqxddd/Mingle/releases/download/v1.0.0/SHA256SUMS.txt). Install Microsoft Edge WebView2 Runtime or the Visual C++ x64 runtime if Windows reports a missing component. Back up `.local/`, `media/`, `output/` and exports before upgrading or uninstalling.

## Choose what leaves your computer

| Feature | Default | With your own DashScope key |
| --- | --- | --- |
| Transcription, waveform, editing, export | Local | Local |
| Clip selection | Transcript keywords and purpose | Sends transcript text, timestamps and instructions for semantic ranking |
| Podcast scripts and speech | Not generated | Sends story material and scripts for generation and speech synthesis |

Click **Mingle → 模型设置** at the top left. Enabling cloud features may incur fees. The key is checked on first use, kept in process memory and discarded on exit. Choose **切回本地并清除** to clear it earlier. Requests already sent cannot be recalled.

Local mode does not disable all network activity. Trending topics, search and public URL imports use third-party services. For login-gated content, use a local file. Do not expose the service to the public internet or share used application folders. See [security notes](SECURITY.md).

<details>
<summary><strong>Run from source</strong> · Python 3.11</summary>

```powershell
git clone https://github.com/dqxddd/Mingle.git
cd Mingle
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py
```

Use the browser tab opened by the launcher. Leave the terminal open; press `Ctrl+C` to stop. The server binds to loopback only. Unlike Windows packages, the source checkout downloads the model on first transcription unless a complete CTranslate2 model is present in `models/small/`. Set `$env:MINGLE_DEVICE = 'cuda'` only if the appropriate libraries are installed. Use `run.py --cloud` for a hidden key prompt or to opt in to an externally supplied `DASHSCOPE_API_KEY`.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe tools\check_public.py
```

See [Windows build notes](packaging/README.md). The browser version does not need the native host.

</details>

## Roadmap

- [x] Windows installer and portable package, bundled transcription model and session-only cloud settings
- [ ] Progress and time estimates for long recordings
- [ ] Export presets and additional subtitle styles

[Report an issue](https://github.com/dqxddd/Mingle/issues) without private recordings, logs or keys. Mingle code is available under [MIT](LICENSE). Third-party packages and model weights retain their respective licenses.
