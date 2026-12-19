"""Review the complete Git index (not untracked files); never print secret values."""
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Manually reviewed screenshots, demo and local artwork. Changed bytes require review.
ARTWORK = {
    "assets/banner.png": "2ee7dd38d0fc428dd4e29bb10fc31736f72aa4a817f797d8c97db0dab8fe0ffa",
    "assets/download.svg": "58e34ece368a6a311f23e66cb5a76f2c32699dda8d5bbc4e974d25b055e86915",
    "assets/editor.png": "66ac62731b71ea25c009be9927cb79eb542d7ec6cc978741f0ff60291421320f",
    "assets/result.png": "d0749b0c2c6385bbf06e3095ce00ed07cd59539c8805ea4f2eaae59c7c302017",
    "assets/workflow.gif": "ec8ddfc6d0b0c8e7763479b3f4e8b3903fdc9d63a8d1df1fc3b53ef4fc35aa08",
}
PUBLIC = re.compile(
    r"(?:\.gitignore|\.gitattributes|README(?:\.en)?\.md|SECURITY\.md|LICENSE|requirements\.txt|"
    r"Mingle\.manifest|MingleWindow\.cs|(?:api|config|desktop|run)\.py|"
    r"packaging/(?:README\.md|(?:Start|windows)\.txt|WaveIcon\.cs|setup\.iss|(?:build|portable)\.py)|"
    r"core/[a-z_]+\.py|rebuild/[a-z0-9_-]+\.(?:js|py|css)|rebuild/(?:edit|mingle)\.html|"
    r"tests/test_[a-z_]+\.py|tools/check_public\.py)"
)
RULES = {
    "provider token": rb"\b(?:sk-|gh[pousr]_|github_pat_|AKIA|LTAI|hf_)[a-zA-Z0-9_-]{16,}",
    "private key": rb"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "credential literal": rb'''(?i)\b(?:api[_-]?key|access[_-]?token|password|secret|authorization|cookie)["']?\s*[:=]\s*["'][^"'\r\n]{10,}["']''',
    "authorization": rb"(?i)\bbearer\s+[a-z0-9._~-]{12,}",
    "local profile": rb"(?i)(?:[a-z]:[\\/]+users[\\/]+|/(?:home|users)/)[\w.\x80-\xff-]+",
    "embedded data": rb"[A-Za-z0-9+/]{180,}={0,2}",
    "URL credentials": rb"(?i)https?://[^\s/<>]+:[^\s/<>]+@",
}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def main():
    if Path(git("rev-parse", "--show-toplevel").decode().strip()).resolve() != ROOT:
        raise SystemExit("Not the Mingle repository")
    records = git("ls-files", "-s", "-z").split(b"\0")[:-1]
    if not records:
        raise SystemExit("Nothing staged or tracked")
    problems = 0
    for record in records:
        meta, raw_name = record.split(b"\t", 1)
        mode, oid, stage = meta.split()
        name = raw_name.decode("utf-8")
        if (name not in ARTWORK and not PUBLIC.fullmatch(name)) or mode != b"100644" or stage != b"0":
            print("Unexpected file, link or mode. Review git status locally.")
            problems += 1
            continue
        data = git("cat-file", "blob", oid.decode())
        if name in ARTWORK:
            if hashlib.sha256(data).hexdigest() != ARTWORK[name]:
                print(name, "artwork changed; review manually before updating its digest")
                problems += 1
            continue
        if len(data) > 600_000 or b"\x00" in data:
            print(name, "unexpected binary or file size")
            problems += 1
        for rule, pattern in RULES.items():
            match = re.search(pattern, data)
            if match:
                print(name, "line", data[:match.start()].count(b"\n") + 1, rule)
                problems += 1
    print(f"Checked {len(records)} Git index entries; {problems} warning(s).")
    return int(problems != 0)


if __name__ == "__main__":
    raise SystemExit(main())
