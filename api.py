"""HTTP adapter for the Mingle workspace; the heavy lifting stays in core/.

接口分三类：
- 只读：素材库、热点、选段记录
- 计算：选段（转写 + 排序）、成片导出
- 写操作：上传素材、采纳刀点

写操作必须带桌面客户端的会话令牌，服务端还会校验 Host / Origin，
避免浏览器里任意网页驱动本机后端（详见 guard_local_client）。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import time
import uuid
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from urllib.parse import urlsplit

from contextlib import asynccontextmanager

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import BASE_DIR, FFMPEG, MEDIA_DIR, SUPPORTED_EXTS, setup_env, setup_logging
from core import broadcast, cache, store
from core.downloader import PLATFORMS, download, extract_url, search_bilibili_video
from core.export import ass_subtitles, make_zip
from core.hotspots import get_hotspots
from core.media import fmt_time, probe, probe_duration, run_media_command, waveform_peaks
from rebuild.brief import Brief, local_selection, semantic_selection
from rebuild.contract import TaskRequest
from rebuild.credential import set_session_key, studio_key
from rebuild.ranking import rank

setup_env()
setup_logging()

@asynccontextmanager
async def lifespan(_app):
    # 启动时按容量上限回收一次缓存：
    # 音轨和试听片段会越攒越多，转写文本最贵所以留着
    try:
        cache.prune()
    except OSError:
        pass
    yield


app = FastAPI(title="Mingle 高光提炼工作台 API", version="2.0.0", lifespan=lifespan)

# ---- 本机服务的安全边界 --------------------------------------------------
# 服务只监听 127.0.0.1，但端口是公开可猜的，浏览器里的任意网站都能向它发请求。
# CORS 只管「能不能读响应」，管不住「请求有没有被执行」，所以另加三道闸：
# Host 白名单（挡 DNS rebinding）、Origin 白名单（挡 CSRF）、会话令牌（挡本机脚本）。
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

# 选段流程的四个阶段。前端按这个顺序渲染进度条，标签也从这里出，
# 不要再在别处散落一份阶段名。
BRIEF_STAGES = ("source", "transcript", "selection", "save")


def allowed_hosts() -> set[str]:
    port = os.environ.get("MINGLE_BIND_PORT", "18231")
    return {f"127.0.0.1:{port}"}


def allowed_origins() -> set[str]:
    return {"http://" + host for host in allowed_hosts()}


app.add_middleware(
    CORSMiddleware,
    allow_origins=sorted(allowed_origins()),
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/media", StaticFiles(directory=MEDIA_DIR), name="media")


@app.middleware("http")
async def guard_local_client(request, call_next):
    """只让本机客户端驱动后端。

    1. Host 必须在白名单里 —— 挡住 DNS rebinding：攻击者把域名解析到 127.0.0.1，
       浏览器会带上攻击者域名的 Host。
    2. Origin 必须在白名单里 —— 挡住 CSRF：浏览器对 POST/PUT/DELETE 一定带 Origin，
       恶意网页的 Origin 不会出现在白名单里。
    3. 写操作还要带本次启动的会话令牌 —— 挡住本机上凭猜测端口发请求的脚本。
    """
    hosts = allowed_hosts()
    host = (request.headers.get("host") or "").lower()
    if host not in hosts:
        return PlainTextResponse("只接受本机访问", status_code=403)

    origin = (request.headers.get("origin") or "").lower()
    if origin and origin not in allowed_origins():
        return PlainTextResponse("来源不被允许", status_code=403)

    # 没有 Origin 时退回用 Sec-Fetch-Site 判断（浏览器对同源请求一定会带）
    fetch_site = (request.headers.get("sec-fetch-site") or "").lower()
    if not origin and fetch_site and fetch_site not in ("same-origin", "none"):
        return PlainTextResponse("来源不被允许", status_code=403)

    token = getattr(request.app.state, "session_token", "")
    if request.method in UNSAFE_METHODS:
        supplied = request.headers.get("x-mingle-token", "")
        if not token or not secrets.compare_digest(supplied.encode(), token.encode()):
            return PlainTextResponse("缺少会话令牌，请从 Mingle 客户端打开页面",
                                    status_code=403)

    response = await call_next(request)
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    return response


@app.get("/api/health")
def health() -> dict:
    """前端启动时探活用"""
    return {"status": "ok", "time": time.time(), "version": app.version}


@app.get("/api/meta")
def get_meta() -> dict:
    """素材导入前的环境提示，以及前端要遵守的阶段约定。"""
    return {
        "cloud_enabled": bool(studio_key()),
        "brief_stages": list(BRIEF_STAGES),
        "notes": {"douyin": "仅尝试公开链接。需要登录时请改用本地文件。"},
    }


@app.put("/api/settings/cloud")
async def enable_cloud(request: Request):
    # Read a small plain-text body directly. Validation errors must never echo input.
    if request.headers.get("content-type", "").split(";")[0] != "text/plain":
        raise HTTPException(415, "请使用纯文本提交凭据。")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 512:
            raise HTTPException(413, "凭据过长。")
        raw.extend(chunk)
    try:
        set_session_key(raw.decode("ascii").strip())
    except ValueError:
        raise HTTPException(400, "凭据为空或格式无效。") from None
    return {"cloud_enabled": True}


@app.delete("/api/settings/cloud")
def disable_cloud():
    set_session_key(None)
    return {"cloud_enabled": False}


@app.post("/api/broadcasts/script")
def podcast_script(story: broadcast.Story):
    try:
        return broadcast.create(story, studio_key(), False)
    except broadcast.BroadcastError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@app.post("/api/broadcasts")
def create_broadcast(story: broadcast.Story):
    try:
        return broadcast.synthesize(story, studio_key())
    except broadcast.BroadcastError as exc:
        raise HTTPException(exc.status, str(exc)) from exc


@app.get("/api/broadcasts/{item}")
def broadcast_audio(item: str):
    if not re.fullmatch(r"[0-9a-f]{64}", item):
        raise HTTPException(404, "没有这条播报")
    path = broadcast.ROOT / (item + ".wav")
    if not path.is_file():
        raise HTTPException(404, "没有这条播报")
    return FileResponse(path, media_type="audio/wav")


@app.get("/api/hotspots")
def hotspots(refresh: bool = False) -> dict:
    data = get_hotspots(refresh=refresh)
    if not data["platforms"]:
        raise HTTPException(502, "热榜获取失败：请检查网络后重试")
    return data


@app.get("/api/hotspots/video")
def hot_video(keyword: str) -> dict:
    keyword = keyword.strip()
    if not keyword:
        raise HTTPException(400, "热点标题不能为空")
    video = search_bilibili_video(keyword)
    if not video:
        raise HTTPException(502, "未搜到相关视频，请手动粘贴链接或选择本地素材")
    return video


def _filename(name: str) -> str:
    return Path(name).name


@app.get("/api/media")
def list_media() -> list[dict]:
    items = []
    for path in sorted(MEDIA_DIR.iterdir(), key=lambda p: p.name.lower()):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTS:
            try:
                size = path.stat().st_size
                duration = probe_duration(path)
            except OSError:
                size, duration = 0, 0.0
            items.append({
                "filename": path.name,
                "size": size,
                "duration": duration,
                "duration_label": fmt_time(duration) if duration else "未知时长",
                "mtime": path.stat().st_mtime,
                "url": f"/media/{path.name}",
            })
    return items


@lru_cache(maxsize=256)
def first_frame(path: Path, size: int, modified_ns: int) -> bytes:
    # Decode from the beginning so the cover is the actual opening frame.
    try:
        result = run_media_command([FFMPEG, "-v", "error", "-threads", "1", "-i", str(path),
                                 "-map", "0:V:0", "-frames:v", "1", "-vf",
                                 "scale=720:480:force_original_aspect_ratio=decrease",
                                 "-c:v", "mjpeg", "-q:v", "3", "-threads", "1",
                                 "-f", "image2pipe", "pipe:1"], capture_output=True, timeout=25)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "读取视频首帧超时") from None
    if result.returncode or not result.stdout:
        raise HTTPException(422, "无法读取视频首帧")
    return result.stdout


@app.get("/api/media/cover")
def media_cover(filename: str):
    path = (MEDIA_DIR / filename).resolve()
    if (path.parent != MEDIA_DIR.resolve() or filename != path.name
            or path.suffix.lower() not in (".mp4", ".mov", ".m4a") or not path.is_file()):
        raise HTTPException(404, "未找到视频素材")
    stat = path.stat()
    return Response(first_frame(path, stat.st_size, stat.st_mtime_ns), media_type="image/jpeg",
                    headers={"Cache-Control": "no-cache"})


@app.post("/api/upload")
async def upload_media(file: UploadFile = File(...)) -> dict:
    name = _filename(file.filename or "")
    if not name or Path(name).suffix.lower() not in SUPPORTED_EXTS:
        raise HTTPException(400, "不支持该文件格式")
    target = MEDIA_DIR / name
    if target.exists():
        stem, suffix = target.stem, target.suffix
        counter = 2
        while target.exists():
            target = MEDIA_DIR / f"{stem}_{counter}{suffix}"
            counter += 1
    with target.open("wb") as output:
        while chunk := await file.read(1024 * 1024):
            output.write(chunk)
    # 落盘后当场验一下是不是真媒体：只查扩展名的话，一个 9 字节的假 .wav
    # 会一路走到转写那步才炸，用户看到的是「音轨提取失败」，很难往上传上想
    try:
        info = probe(target)
        valid = (info.has_video or info.has_audio) and target.stat().st_size > 0
    except OSError:
        valid = False
    if not valid:
        target.unlink(missing_ok=True)
        raise HTTPException(400, "这个文件不是有效的音视频，换一个再试")
    return {"filename": target.name}


@app.post("/api/r1/candidates")
def local_candidates(request: TaskRequest,
                     language: Literal["zh", "en", "auto"] = "zh",
                     model: Literal["tiny", "base", "small", "medium"] = "small") -> dict:
    """对上传接口返回的本地文件生成按时间排列的候选。"""
    from rebuild.r1_pipeline import run_r1

    source = (MEDIA_DIR / request.source).resolve()
    if source.parent != MEDIA_DIR.resolve() or source.name != request.source:
        raise HTTPException(400, "请使用上传接口返回的文件名")
    if not source.is_file() or source.suffix.lower() not in SUPPORTED_EXTS:
        raise HTTPException(404, "素材不存在或格式不支持")
    try:
        # 流水线锁：同一时刻只跑一个转写。
        # Whisper 本身吃满 GPU/CPU，并发跑只会互相拖慢；
        # 顺带挡住「清理缓存」把正在写的音轨删掉
        from filelock import FileLock
        with FileLock(store.PIPELINE_LOCK):
            return run_r1(request, language=language, model_size=model, source_path=source)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/")
def home():
    return RedirectResponse("/mingle")


@app.get("/mingle")
def mingle_home():
    return FileResponse(BASE_DIR / "rebuild" / "mingle.html", headers={"Cache-Control": "no-store"})


@app.get("/mingle/client.js")
def mingle_client():
    return FileResponse(BASE_DIR / "rebuild" / "mingle.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/mingle/theme.css")
def mingle_theme():
    return FileResponse(BASE_DIR / "rebuild" / "theme.css", media_type="text/css", headers={"Cache-Control": "no-store"})


@app.get("/mingle/memory.js")
def mingle_memory():
    return FileResponse(BASE_DIR / "rebuild" / "memory.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/mingle/memory-data.js")
def mingle_memory_data():
    return FileResponse(BASE_DIR / "rebuild" / "memory-data.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/mingle/favorites.js")
def mingle_favorites():
    return FileResponse(BASE_DIR / "rebuild" / "favorites.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/mingle/native-bridge.js")
def mingle_native_bridge():
    return FileResponse(BASE_DIR / "rebuild" / "native-bridge.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/mingle/favorites-data.js")
def mingle_favorites_data():
    return FileResponse(BASE_DIR / "rebuild" / "favorites-data.js", media_type="text/javascript", headers={"Cache-Control": "no-store"})


@app.get("/studio")
def creator_studio(job: str | None = None):
    return RedirectResponse("/mingle")


@app.get("/room")
def highlight_room(job: str | None = None, run: str | None = None, advanced: bool = False, work: str | None = None):
    if work:
        return FileResponse(BASE_DIR / "rebuild" / "edit.html", headers={"Cache-Control": "no-store"})
    return RedirectResponse("/mingle")


@app.post("/api/studio")
def analyze_task(request: TaskRequest, language: Literal["zh", "en", "auto"] = "zh",
                 model: Literal["tiny", "base", "small", "medium"] = "small"):
    result = local_candidates(request, language, model)
    result["candidates"] = rank(result, request)
    return save_studio(result)


@app.post("/api/studio/brief")
def analyze_brief(brief: Brief):
    for event in brief_events(brief):
        if "result" in event:
            return event["result"]


@app.post("/api/studio/brief/progress")
def brief_progress(brief: Brief):
    def lines():
        try:
            for event in brief_events(brief):
                yield json.dumps(event, ensure_ascii=False) + "\n"
        except HTTPException as exc:
            yield json.dumps({"error": exc.detail}, ensure_ascii=False) + "\n"
        except Exception:
            import logging
            logging.getLogger(__name__).exception("选段任务失败")
            yield json.dumps({"error": "处理失败，请检查服务日志后重试"}, ensure_ascii=False) + "\n"
    return StreamingResponse(lines(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


def brief_events(brief: Brief):
    from openai import APIError
    from pydantic import ValidationError

    source = brief.source
    url = extract_url(source)
    yield {"stage": "source", "label": "正在获取链接素材" if url else "正在检查本地素材"}
    if url:
        host = (urlsplit(url).hostname or "").lower()
        domains = PLATFORMS["bilibili"] + PLATFORMS["douyin"]
        if not any(host == domain or host.endswith("." + domain) for domain in domains):
            raise HTTPException(400, "请粘贴 B 站或抖音视频链接")
        try:
            from filelock import FileLock
            # 下载锁只管下载：以前这里和整条流水线共用一把锁，
            # 一次几分钟的转写会把所有要下载素材的请求一起卡住。
            with FileLock(store.DOWNLOAD_LOCK):
                media = download(url)
        except RuntimeError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not probe(media).has_video:
            raise HTTPException(422, "下载的素材缺少画面，请重新导入视频")
        source = media.name
    task = TaskRequest(source=source, topic="原声选段")
    yield {"stage": "transcript", "label": "正在准备音轨和转写文本"}
    result = local_candidates(task, "auto")
    key = studio_key()
    yield {"stage": "selection", "label": "正在按剪辑要求进行模型选段" if key else "正在按剪辑要求匹配原文"}
    if key:
        try:
            clips = semantic_selection(result, brief, key)
        except (APIError, ValidationError) as exc:
            raise HTTPException(502, "模型请求失败或返回格式异常，请检查密钥、模型及网络后重试") from None
    else:
        clips = local_selection(result, brief)
    result.update(candidates=clips, mode="semantic" if key else "local",
                  request={"source": url or source, "instruction": brief.instruction})
    yield {"stage": "save", "label": "正在保存候选片段"}
    yield {"result": save_studio(result)}


def save_studio(result):
    result.update(version="r4", status="ranked", id=uuid.uuid4().hex)
    with store.database() as db:
        db.execute("INSERT INTO studio_runs VALUES (?,?)",
                   (result["id"], json.dumps(result, ensure_ascii=False)))
    return result


def read_studio(db, run):
    row = db.execute("SELECT result FROM studio_runs WHERE id=?", (run,)).fetchone()
    if not row:
        raise HTTPException(404, "找不到这次选段记录")
    return json.loads(row[0])


@app.get("/api/studio/{run}")
def studio_record(run: str):
    with store.database() as db:
        result = read_studio(db, run)
        result["choices"] = [dict(r) for r in db.execute("SELECT * FROM studio_choices WHERE run=?", (run,))]
    return result


class StudioChoice(BaseModel):
    first: int = Field(ge=0)
    last: int = Field(ge=0)
    accepted: bool
    start: float | None = Field(None, ge=0, allow_inf_nan=False)
    end: float | None = Field(None, gt=0, allow_inf_nan=False)


@app.put("/api/studio/{run}/{clip}")
def choose(run: str, clip: int, choice: StudioChoice):
    with store.database() as db:
        result = read_studio(db, run)
        if not any(c["id"] == clip for c in result["candidates"]):
            raise HTTPException(404, "片段不存在")
        if not choice.first <= choice.last < len(result["segments"]):
            raise HTTPException(422, "起止语句顺序无效")
        if (choice.start is None) != (choice.end is None):
            raise HTTPException(422, "请同时提供两个刀点")
        if choice.start is not None:
            validate_edit(result, choice.start, choice.end)
        db.execute("BEGIN IMMEDIATE")
        db.execute("INSERT OR REPLACE INTO studio_choices(run,clip,first,last,accepted,start,end) VALUES (?,?,?,?,?,?,?)",
                   (run, clip, choice.first, choice.last, choice.accepted, choice.start, choice.end))
    return choice


def preview_slice(source: Path, start: float, end: float, video: bool):
    from filelock import FileLock

    if not source.is_file():
        raise HTTPException(404, "原素材已移动")
    stat = source.stat()
    identity = (str(source.resolve()), stat.st_size, stat.st_mtime_ns, start, end, video)
    key = hashlib.sha256(repr(identity).encode()).hexdigest()
    folder = cache.PREVIEW_DIR
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / (key + (".mp4" if video else ".m4a"))
    with FileLock(str(dest) + ".lock"):
        if not dest.exists():
            with TemporaryDirectory(dir=folder) as tmp:
                part = Path(tmp) / dest.name
                codecs = ["-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p"] if video else ["-vn"]
                proc = run_media_command([FFMPEG, "-loglevel", "error", "-ss", str(start), "-i", str(source),
                                       "-t", str(end-start), *codecs, "-c:a", "aac", "-movflags", "+faststart",
                                       str(part)], capture_output=True)
                if proc.returncode:
                    raise HTTPException(422, "片段预览生成失败")
                part.replace(dest)
    return FileResponse(dest, media_type="video/mp4" if video else "audio/mp4")


@app.get("/api/studio/{run}/preview/range")
def studio_preview(run: str, first: int, last: int):
    result = studio_record(run)
    rows = result["segments"]
    if not 0 <= first <= last < len(rows):
        raise HTTPException(422, "起止语句无效")
    return preview_slice(MEDIA_DIR / result["filename"], rows[first]["start"], rows[last]["end"], result["is_video"])


def validate_edit(result, start, end):
    if not 0 <= start < end <= result["duration"] + .001 or end - start < .049:
        raise HTTPException(422, "刀点超出素材范围或片段过短")


@app.get("/api/studio/{run}/edit/preview")
def edit_preview(run: str, start: float, end: float):
    result = studio_record(run)
    validate_edit(result, start, end)
    return preview_slice(MEDIA_DIR / result["filename"], start, end, result["is_video"])


@app.get("/api/studio/{run}/edit/wave")
def edit_wave(run: str, start: float, end: float):
    result = studio_record(run)
    validate_edit(result, start, end)
    if end - start > 600: raise HTTPException(422, "请缩小波形窗口")
    peaks = waveform_peaks(MEDIA_DIR / result["filename"], start, end)
    if peaks is None: raise HTTPException(422, "无法读取波形")
    return peaks


class EditPart(BaseModel):
    start: float
    end: float


@app.post("/api/studio/{run}/edit/sequence")
def export_sequence(run: str, parts: list[EditPart]):
    result = studio_record(run)
    if not 1 <= len(parts) <= 40: raise HTTPException(422, "请选择1至40段")
    for part in parts: validate_edit(result, part.start, part.end)
    suffix = ".mp4" if result["is_video"] else ".m4a"
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [Path(preview_slice(MEDIA_DIR / result["filename"], p.start, p.end, result["is_video"]).path)
                 for p in parts]
        (root / "parts.txt").write_text(
            "".join("file '" + p.as_posix().replace("'", "'\\''") + "'\n" for p in paths), encoding="utf8")
        dest = root / ("sequence" + suffix)
        proc = run_media_command([FFMPEG, "-v", "error", "-f", "concat", "-safe", "0", "-i", str(root / "parts.txt"),
                                  "-c", "copy", "-movflags", "+faststart", str(dest)], capture_output=True)
        if proc.returncode: raise HTTPException(422, "成片导出失败")
        return Response(dest.read_bytes(), media_type="video/mp4" if result["is_video"] else "audio/mp4",
                        headers={"Content-Disposition": f'attachment; filename="sequence{suffix}"'})


def _clip_range(result: dict, clip_id, original: bool):
    """解析导出范围：original=True 用推荐范围，否则用保存的刀点。

    返回 (候选片段, start, end, 源媒体, 句子组)。"""
    choice = next((c for c in result["choices"] if c["clip"] == clip_id and c["accepted"]), None)
    picked = next((c for c in result["candidates"] if c["id"] == clip_id), None)
    if picked is None:
        raise HTTPException(404, "片段不存在")
    if original:
        choice = picked
    if not choice:
        raise HTTPException(409, "请先保存采纳范围")
    group = result["segments"][choice["first"]:choice["last"] + 1]
    start, end = group[0]["start"], group[-1]["end"]
    if not original and choice.get("start") is not None:
        start, end = choice["start"], choice["end"]
    src = MEDIA_DIR / result["filename"]
    if not src.is_file():
        raise HTTPException(404, "原素材已移动")
    return picked, start, end, src, group


def _render_clip_media(result: dict, src: Path, start: float, end: float, folder: Path):
    """渲染片段媒体（不烧录字幕），返回 (文件, ass 文本)。"""
    media = folder / ("clip.mp4" if result["is_video"] else "clip.m4a")
    args = ["-c:v", "libx264", "-pix_fmt", "yuv420p"] if result["is_video"] else ["-vn"]
    ass_text = None
    args += ["-sn"]
    proc = run_media_command([FFMPEG, "-loglevel", "error", "-ss", str(start), "-i", str(src),
                              "-t", str(end - start), *args, "-c:a", "aac", "-movflags", "+faststart",
                              str(media)], capture_output=True, cwd=folder)
    if proc.returncode:
        raise HTTPException(422, "媒体导出失败")
    return media, ass_text


def _clip_extras(result: dict, src: Path, picked: dict, start: float, end: float,
                 group: list, ass_text, original: bool) -> dict:
    """ZIP 包里的字幕与选段说明。"""
    note = {"source": src.name, "request": result["request"], "recommended": picked,
            ("exported" if original else "adopted"): {"start": start, "end": end, "sentences": group}}
    extras = {"clip.srt": subtitles(result, {"start": start, "end": end}),
              "selection.json": json.dumps(note, ensure_ascii=False, indent=2)}
    if ass_text:
        extras["clip.ass"] = ass_text
    return extras


@app.get("/api/studio/{run}/{clip}/bundle")
def studio_bundle(run: str, clip: int, original: bool = False, media_only: bool = False):
    result = studio_record(run)
    picked, start, end, src, group = _clip_range(result, clip, original)
    with TemporaryDirectory() as folder:
        media, ass_text = _render_clip_media(result, src, start, end, Path(folder))
        if media_only:
            return Response(media.read_bytes(), media_type="video/mp4" if result["is_video"] else "audio/mp4",
                            headers={"Content-Disposition": f'attachment; filename="clip-{clip}{media.suffix}'})
        extras = _clip_extras(result, src, picked, start, end, group, ass_text, original)
        data = make_zip([media], extras)
    return Response(data, media_type="application/zip", headers={
        "Content-Disposition": f'attachment; filename="clip-{clip}.zip"'})


class BatchExportBody(BaseModel):
    dir: str
    clip_ids: list[int]


@app.post("/api/studio/{run}/export-batch")
def studio_export_batch(run: str, body: BatchExportBody):
    """把当前任务选中的候选逐段写入用户选定的文件夹；每段一条导出记录。"""
    result = studio_record(run)
    folder = Path(body.dir)
    if not folder.is_absolute() or not folder.is_dir():
        raise HTTPException(422, "保存目录无效")
    files, used = [], set()
    for idx, clip_id in enumerate(body.clip_ids, 1):
        try:
            picked, start, end, src, group = _clip_range(result, clip_id, original=False)
        except HTTPException as exc:
            if exc.status_code != 409:
                raise
            picked, start, end, src, group = _clip_range(result, clip_id, original=True)
        suffix = ".mp4" if result["is_video"] else ".m4a"
        clean = re.sub(r'[\\/:*?"<>|\s]+', '_', (picked.get("title") or f"clip{clip_id}"))[:40].strip('_')
        base = f"{idx:02d}-{clean}"
        filename = base + suffix
        k = 2
        while filename.lower() in used:
            filename = f"{base}-{k}{suffix}"; k += 1
        used.add(filename.lower())
        dest = folder / filename
        with TemporaryDirectory() as tmp:
            media, ass_text = _render_clip_media(result, src, start, end, Path(tmp))
            shutil.copyfile(media, dest)
        files.append({"name": picked.get("title") or filename, "format": "MP4" if suffix == ".mp4" else "M4A",
                      "durationLabel": fmt_time(end - start), "filename": dest.name,
                      "clipId": clip_id, "size": dest.stat().st_size})
        payload = {"name": picked.get("title") or dest.name, "format": files[-1]["format"],
                   "mediaType": "video" if result["is_video"] else "audio",
                   "durationLabel": files[-1]["durationLabel"], "dir": str(dest.parent),
                   "filename": dest.name, "source": {"run": run, "id": str(clip_id)},
                   "exportedAt": time.strftime("%m-%d %H:%M")}
        with store.database() as db:
            db.execute("INSERT INTO mingle_exports (id, dir, filename, payload, created_at) VALUES (?,?,?,?,?)",
                       (uuid.uuid4().hex, str(dest.parent), dest.name, json.dumps(payload, ensure_ascii=False), time.time()))
    return {"dir": str(folder), "files": files}


def _export_target(path: str, expect: str) -> Path:
    """校验桌面客户端传来的保存路径：绝对路径 + 扩展名匹配。

    路径来自宿主的系统另存对话框，客户端确认过覆盖；这里只挡明显非法的。
    """
    dest = Path(path)
    if not dest.is_absolute() or dest.is_dir():
        raise HTTPException(422, "保存路径无效")
    if dest.suffix.lower() != expect:
        raise HTTPException(422, "请保存为 " + expect[1:] + " 文件")
    return dest


class ExportFileBody(BaseModel):
    path: str
    media_only: bool = True
    original: bool = False


@app.post("/api/studio/{run}/{clip}/export-file")
def studio_export_file(run: str, clip: int, body: ExportFileBody):
    """渲染片段并写到用户选定的路径；写盘成功才算「已导出」。"""
    result = studio_record(run)
    picked, start, end, src, group = _clip_range(result, clip, body.original)
    suffix = ".mp4" if result["is_video"] else ".m4a"
    dest = _export_target(body.path, suffix if body.media_only else ".zip")
    with TemporaryDirectory() as folder:
        media, ass_text = _render_clip_media(result, src, start, end, Path(folder))
        if body.media_only:
            shutil.copyfile(media, dest)
        else:
            extras = _clip_extras(result, src, picked, start, end, group, ass_text, body.original)
            dest.write_bytes(make_zip([media], extras))
    return finished_export(dest, result, end-start, picked.get('title') or dest.stem, {"run":run,"id":str(clip)})


class SequenceExportBody(BaseModel):
    path: str
    parts: list[EditPart]


@app.post("/api/studio/{run}/export-sequence-file")
def export_sequence_file(run: str, body: SequenceExportBody):
    """拼接成片并写到用户选定的路径。"""
    result = studio_record(run)
    suffix = ".mp4" if result["is_video"] else ".m4a"
    dest = _export_target(body.path, suffix)
    parts = body.parts
    if not 1 <= len(parts) <= 40:
        raise HTTPException(422, "请选择1至40段")
    for part in parts:
        validate_edit(result, part.start, part.end)
    with TemporaryDirectory() as folder:
        root = Path(folder)
        paths = [Path(preview_slice(MEDIA_DIR / result["filename"], p.start, p.end, result["is_video"]).path)
                 for p in parts]
        (root / "parts.txt").write_text(
            "".join("file '" + p.as_posix().replace("'", "'\\''") + "'\n" for p in paths), encoding="utf8")
        joined = root / ("sequence" + suffix)
        proc = run_media_command([FFMPEG, "-v", "error", "-f", "concat", "-safe", "0", "-i", str(root / "parts.txt"),
                                  "-c", "copy", "-movflags", "+faststart", str(joined)], capture_output=True)
        if proc.returncode:
            raise HTTPException(422, "成片导出失败")
        shutil.copyfile(joined, dest)
    return finished_export(dest, result, sum(p.end-p.start for p in parts), dest.stem, {"run":run})


# ---- 收藏片段与导出记录 ----------------------------------------------------
# 都落在 works.sqlite3：收藏是要攒多年的数据，不能放 localStorage
# （端口被占退随机端口时 origin 一变就全丢）。

class FavoriteBody(BaseModel):
    clip: dict
    note: str | None = None


def _stamp() -> str:
    return time.strftime("%m-%d %H:%M")


@app.get("/api/mingle/favorites")
def favorites_list() -> list[dict]:
    """收藏列表，按收藏时间倒序。旧版迁移的收藏缺素材信息，这里按 run 懒回填。"""
    with store.database() as db:
        rows = db.execute("SELECT run, clip, payload FROM mingle_favorites ORDER BY created_at DESC, rowid DESC")
        out = []
        for r in rows:
            payload = json.loads(r["payload"])
            if not payload.get("sourceMedia"):
                row = db.execute("SELECT json_extract(result,'$.filename') AS fn, json_extract(result,'$.is_video') AS iv"
                                 " FROM studio_runs WHERE id=?", (r["run"],)).fetchone()
                if row and row["fn"]:
                    payload["sourceMedia"] = row["fn"]
                    payload.setdefault("mediaType", "video" if row["iv"] else "audio")
                    db.execute("UPDATE mingle_favorites SET payload=? WHERE run=? AND clip=?",
                               (json.dumps(payload, ensure_ascii=False), r["run"], r["clip"]))
            out.append(payload)
        return out


@app.post("/api/mingle/favorites")
def favorites_save(body: FavoriteBody) -> dict:
    """收藏/更新。同一 run+clip 重复收藏视为更新（置顶），不追加。"""
    clip = body.clip
    run, clip_id = str(clip.get("run", "")), str(clip.get("id", ""))
    if not run or not clip_id:
        raise HTTPException(422, "收藏对象缺少 run/id")
    payload = dict(clip)
    payload["favoriteAt"] = _stamp()
    if body.note:
        payload["favoriteNote"] = body.note
    payload.setdefault("mediaPresent", True)
    payload.setdefault("mediaType", "video")
    with store.database() as db:
        # 重复收藏视为更新：新收藏没带剪辑范围时不降级，保留旧的 savedEdit
        old = db.execute("SELECT payload FROM mingle_favorites WHERE run=? AND clip=?",
                         (run, clip_id)).fetchone()
        if old:
            previous = json.loads(old["payload"])
            if not payload.get("savedEdit") and previous.get("savedEdit"):
                payload["savedEdit"] = previous["savedEdit"]
        db.execute("INSERT OR REPLACE INTO mingle_favorites (run, clip, payload, created_at) VALUES (?,?,?,?)",
                   (run, clip_id, json.dumps(payload, ensure_ascii=False), time.time()))
    return {"key": run + ":" + clip_id, "favoriteAt": payload["favoriteAt"]}


@app.delete("/api/mingle/favorites/{key}")
def favorites_delete(key: str) -> dict:
    run, _, clip_id = key.partition(":")
    if not clip_id:
        raise HTTPException(422, "收藏 key 无效")
    with store.database() as db:
        db.execute("DELETE FROM mingle_favorites WHERE run=? AND clip=?", (run, clip_id))
    return {"ok": True}


class ExportRecordBody(BaseModel):
    name: str
    format: str
    mediaType: str = "video"
    durationLabel: str = ""
    dir: str
    filename: str
    source: dict | None = None


def finished_export(dest, result, seconds, name, source):
    fmt = dest.suffix[1:].upper()
    rec = ExportRecordBody(name=name, format=fmt, mediaType="video" if result["is_video"] else "audio",
                           durationLabel=fmt_time(seconds), dir=str(dest.parent), filename=dest.name, source=source)
    exports_record(rec)
    return {**rec.model_dump(), "size":dest.stat().st_size}


@app.get("/api/mingle/exports")
def exports_list() -> list[dict]:
    """导出记录，按时间倒序；每条渲染前顺手 stat 一次真实文件。"""
    with store.database() as db:
        rows = db.execute("SELECT id, dir, filename, payload FROM mingle_exports ORDER BY created_at DESC")
        records = []
        for r in rows:
            rec = json.loads(r["payload"])
            rec["key"] = r["id"]
            rec["present"] = bool(r["dir"]) and (Path(r["dir"]) / r["filename"]).is_file()
            records.append(rec)
        return records


@app.post("/api/mingle/exports")
def exports_record(rec: ExportRecordBody) -> dict:
    """追加一条导出记录。只在文件写盘成功后调用（见 favorites.js 契约）。"""
    folder = Path(rec.dir)
    if not folder.is_absolute() or not folder.is_dir():
        raise HTTPException(422, "导出目录无效")
    payload = {"name": rec.name, "format": rec.format, "mediaType": rec.mediaType,
               "durationLabel": rec.durationLabel, "dir": rec.dir, "filename": rec.filename,
               "source": rec.source, "exportedAt": _stamp()}
    with store.database() as db:
        db.execute("INSERT INTO mingle_exports (id, dir, filename, payload, created_at) VALUES (?,?,?,?,?)",
                   (uuid.uuid4().hex, rec.dir, rec.filename, json.dumps(payload, ensure_ascii=False), time.time()))
        # 只留最近 200 条，最早的自动淘汰；文件本身不动
        db.execute("DELETE FROM mingle_exports WHERE id NOT IN "
                   "(SELECT id FROM mingle_exports ORDER BY created_at DESC LIMIT 200)")
    return {"ok": True}


@app.delete("/api/mingle/exports/{key}")
def exports_delete(key: str) -> dict:
    """只删记录，不动文件。"""
    with store.database() as db:
        db.execute("DELETE FROM mingle_exports WHERE id=?", (key,))
    return {"ok": True}


@app.get("/api/mingle/memory-clips")
def memory_clips():
    """Project one historical extraction into one searchable group, including its saved cuts."""
    groups = []
    with store.database() as db:
        choices = {(c["run"], c["clip"]): c for c in db.execute("SELECT * FROM studio_choices WHERE accepted=1")}
        for row in db.execute("SELECT id,result FROM studio_runs ORDER BY rowid DESC"):
            run = row["id"]
            result = json.loads(row["result"])
            name = result["filename"]
            rows = result["segments"]
            clips = []
            for index, c in enumerate(result["candidates"], 1):
                clip = dict(id=f"c{c['id']}", clipId=c['id'], index=index, first=c['first'], last=c['last'],
                            startSec=c['start'], endSec=c['end'], quote=c.get('text') or c['quote'],
                            timecode=fmt_time(c['start'])+' — '+fmt_time(c['end']))
                saved = choices.get((run, c['id']))
                if saved is not None:
                    f, l = saved['first'], saved['last']
                    clip['savedEdit'] = dict(version='当前保存版', label='已剪辑', first=f, last=l,
                        startSec=saved['start'] if saved['start'] is not None else rows[f]['start'],
                        endSec=saved['end'] if saved['end'] is not None else rows[l]['end'])
                clips.append(clip)
            groups.append(dict(id='run-'+run, runId=run, kind='video', real=True, demo=False,
                               title=Path(name).stem, sourceMedia=name, createdAt='', clips=clips,
                               instruction=result['request'].get('instruction') or result['request'].get('topic',''),
                               mediaPresent=(MEDIA_DIR/name).is_file()))
    return groups


@app.get("/api/mingle/memory-broadcasts")
def memory_broadcasts() -> list[dict]:
    """记忆空间的播客记忆：真实生成过的播客（broadcasts/ 里的文稿与音频）。

    文稿 json 按故事素材哈希命名，音频按「文稿+音色」哈希命名；这里把每个
    文稿和它能配上的音频（各音色组合各算一版）拼成可播的记忆条目。
    """
    combos = [('Cherry', 'Ethan'), ('Ethan', 'Cherry'), ('Cherry', 'Cherry'), ('Ethan', 'Ethan')]
    episodes = []
    for script_path in sorted(broadcast.ROOT.glob('*.json')):
        try:
            data = json.loads(script_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        try:
            turns = broadcast.cached_script(data).model_dump()['turns']
        except ValueError:
            continue
        versions = []
        for host_voice, guest_voice in combos:
            digest = broadcast.cache_id(['podcast-audio-1', broadcast.MODEL, host_voice, guest_voice,
                                         {'turns': turns}])
            wav = broadcast.ROOT / (digest + '.wav')
            if wav.is_file():
                versions.append({'id': digest, 'ready': True, 'url': f'/api/broadcasts/{digest}',
                                 'createdAt': time.strftime('%m-%d %H:%M', time.localtime(wav.stat().st_mtime)),
                                 'durationLabel': fmt_time(probe_duration(wav))})
        versions.sort(key=lambda v: v['createdAt'], reverse=True)
        for rank, v in enumerate(reversed(versions)):
            v['label'] = '第 ' + str(rank + 1) + ' 版'
        if versions:
            versions[0]['label'] = versions[0]['label'] if len(versions) > 1 else '本期'
        first = turns[0].get('text', '') if isinstance(turns[0], dict) else ''
        title = data.get('title') or (first[:28] + ('…' if len(first) > 28 else ''))
        episodes.append({
            'id': 'bc-' + script_path.stem,
            'kind': 'podcast',
            'title': title,
            'createdAt': time.strftime('%Y-%m-%d %H:%M', time.localtime(script_path.stat().st_mtime)),
            'status': 'audio_ready' if versions else 'script_ready_tts',
            'versions': versions,
            'rounds': [{'speaker': '主持人' if t.get('role') == 'host' else '搭档', 'text': t.get('text', '')}
                       for t in turns if isinstance(t, dict)],
        })
    episodes.sort(key=lambda e: e['createdAt'], reverse=True)
    return episodes


class MediaDeleteBody(BaseModel):
    filename: str


@app.post("/api/media/delete")
def media_delete(body: MediaDeleteBody) -> dict:
    """删除素材文件。只允许 MEDIA_DIR 顶层的同名文件，防路径穿越。"""
    target = (MEDIA_DIR / body.filename).resolve()
    if target.parent != MEDIA_DIR.resolve() or target.name != body.filename:
        raise HTTPException(422, "非法的素材路径")
    if not target.is_file():
        raise HTTPException(404, "素材不存在或已删除")
    target.unlink()
    return {"ok": True}


@app.get("/api/mingle/index")
def mingle_index():
    """最近提取列表：只取候选片段的摘要，不带整份转写。"""
    with store.database() as db:
        rows = db.execute("""SELECT id, json_extract(result,'$.filename') AS name,
                           json_extract(result,'$.request.instruction') AS instruction,
                           json_extract(result,'$.candidates') AS clips
                           FROM studio_runs ORDER BY rowid DESC""")
        choices = {(r["run"], r["clip"]): dict(r) for r in db.execute("SELECT * FROM studio_choices")}
        records = []
        for row in rows:
            clips = json.loads(row["clips"] or "[]")
            for clip in clips:
                clip["choice"] = choices.get((row["id"], clip["id"]))
            records.append(dict(id=row["id"], name=row["name"], instruction=row["instruction"], clips=clips))
        return records


@app.get("/api/studio-history")
def studio_history():
    with store.database() as db:
        rows = db.execute("""SELECT id, json_extract(result,'$.filename') AS name,
                           json_extract(result,'$.request.instruction') AS instruction
                           FROM studio_runs ORDER BY rowid DESC LIMIT 12""")
        return [dict(row) for row in rows]


def subtitles(result, clip):
    def stamp(seconds):
        minutes, ms = divmod(round(seconds * 1000), 60000)
        h, m = divmod(minutes, 60)
        sec, ms = divmod(ms, 1000)
        return f"{h:02}:{m:02}:{sec:02},{ms:03}"

    cues = []
    for seg in result["segments"]:
        a = max(clip["start"], seg["start"])
        b = min(clip["end"], seg["end"])
        if b > a:
            cues.append(f"{len(cues)+1}\n{stamp(a-clip['start'])} --> {stamp(b-clip['start'])}\n{seg['text']}\n")
    return "\n".join(cues)


@app.get("/api/storage")
def storage():
    """缓存占用：按类型分开统计。"""
    return cache.usage()


@app.delete("/api/storage/cache")
def clear_cache(keep_transcripts: bool = True):
    """清理缓存。

    默认保留转写文本 —— 它重建要跑一遍 Whisper，最贵；
    音轨和试听片段重抽只要几秒，可以放心丢。
    """
    from filelock import FileLock, Timeout

    store.DATABASE.parent.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(store.PIPELINE_LOCK, timeout=0), FileLock(store.DOWNLOAD_LOCK, timeout=0):
            cache.clear(keep_transcripts=keep_transcripts)
    except Timeout:
        raise HTTPException(409, "提取中，请在完成后清理缓存")
    return cache.usage()
