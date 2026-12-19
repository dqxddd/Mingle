# Windows x64 build · 1.0.0

Use a clean checkout and an empty working directory **outside the checkout**. Build on Windows with x64 CPython 3.11, .NET Framework 4.x `csc.exe`, and Inno Setup 6.7.3. The desktop program uses the system WebView2 Runtime. Do not build from an installed copy of Mingle.

Place the following in the build directory, using the exact names shown:

- `cpy.zip` — [CPython 3.11.9 x64 NuGet archive](https://api.nuget.org/v3-flatcontainer/python/3.11.9/python.3.11.9.nupkg).
- `wv.zip` — [WebView2 SDK 1.0.2365.46](https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.2365.46/microsoft.web.webview2.1.0.2365.46.nupkg).
- `whisper.LICENSE` — [Whisper MIT license](https://github.com/openai/whisper/blob/main/LICENSE) as raw text.
- `small/` — [Systran faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120): `model.bin`, `config.json`, `tokenizer.json`, `vocabulary.txt`. The build verifies each input above by SHA-256.

Run in PowerShell from the repository root. Use a new build directory for every release. Review dependency versions and licenses before shipping. The version list pins packages, not wheel hashes.

```powershell
$work = (Resolve-Path ..\windows-build).Path
py -3.11 -m pip install --no-compile --no-deps --target "$work\packages" -r packaging\windows.txt
py -3.11 packaging\build.py $work "$work\small"
ISCC.exe "/DBuildDir=$work" packaging\setup.iss
py -3.11 packaging\portable.py $work
```

Never run the program in `payload/`: it must remain pristine. Test only installed or extracted copies. Verify the desktop host, local mode, model settings, selection and export before publishing. Check the archive list and validate the remote digests after uploading. The build does not sign binaries or publish anything.
