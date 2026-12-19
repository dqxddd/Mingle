"""链接输入：把 B站 / 抖音 / YouTube 等平台的视频抓到本地。

抓下来的文件统一进 media/，后续走同一条五阶段流水线，
所以「链接输入」和「本地文件」在下游完全等价。
"""
from __future__ import annotations

import logging
import re
from pathlib import Path
from urllib.parse import urlparse

import yt_dlp
import requests

from config import FFMPEG, MEDIA_DIR

logger = logging.getLogger(__name__)

# 常见平台的域名特征，只用于给出更友好的提示，不参与下载逻辑
PLATFORMS = {
    "bilibili": ("bilibili.com", "b23.tv"),
    "douyin": ("douyin.com", "iesdouyin.com"),
    "youtube": ("youtube.com", "youtu.be"),
    "kuaishou": ("kuaishou.com", "v.kuaishou.com"),
}

# Windows 文件名非法字符
_ILLEGAL = re.compile(r'[\\/:*?"<>|\r\n\t]')

# 从任意文本里找链接
_URL_RE = re.compile(r"https?://[^\s<>\"'，。；！？、）】》]+", re.IGNORECASE)


def extract_url(text: str) -> str | None:
    """从一段文本里挖出第一条链接，挖不到返回 None。

    抖音、小红书的分享是整段话（带口令、表情、时间戳），用户会直接整段粘贴：
        「7.92 复制打开抖音，看看【xx的作品】…… https://v.douyin.com/xxx/ :2pm 06/08」
    所以不能要求输入框里必须是裸链接。这里按空白截断，正好把链接单独取出来。
    """
    if not text:
        return None
    match = _URL_RE.search(text)
    if not match:
        return None
    url = match.group(0).rstrip("，。、；：！？）】》》\"'")
    return url if urlparse(url).netloc else None


def is_url(text: str) -> bool:
    """只要文本里能挖出链接，就当链接输入处理"""
    return extract_url(text) is not None


def detect_platform(url: str) -> str:
    host = (urlparse(url).netloc or "").lower()
    for name, domains in PLATFORMS.items():
        if any(d in host for d in domains):
            return name
    return "generic"


_BILI_SESSION = None


def _bilibili_session():
    """B站搜索接口风控要求 buvid cookie，先访问首页种 cookie 再搜。"""
    global _BILI_SESSION
    if _BILI_SESSION is None:
        session = requests.Session()
        session.headers.update({
            "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                           "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"),
            "Referer": "https://www.bilibili.com/",
        })
        session.get("https://www.bilibili.com/", timeout=10)
        _BILI_SESSION = session
    return _BILI_SESSION


def pick_video(payload: dict) -> dict | None:
    """从搜索响应里取第一条带 bvid 的结果，标题去掉关键词高亮标签。"""
    for item in (payload.get("data") or {}).get("result") or []:
        bvid = item.get("bvid")
        if not bvid:
            continue
        pic = item.get("pic") or ""
        if pic.startswith("//"):
            pic = "https:" + pic
        return {"title": re.sub(r"<[^>]+>", "", item.get("title") or "").strip(),
                "url": f"https://www.bilibili.com/video/{bvid}",
                "duration": item.get("duration") or "",
                "pic": pic}
    return None


def search_bilibili_video(keyword: str) -> dict | None:
    """按热点标题搜 B站视频，返回首条相关结果；cookie 失效时重建会话重试一次。"""
    global _BILI_SESSION
    for _ in range(2):
        try:
            resp = _bilibili_session().get(
                "https://api.bilibili.com/x/web-interface/search/type",
                params={"search_type": "video", "keyword": keyword, "page": 1}, timeout=10)
            payload = resp.json()
        except (requests.RequestException, ValueError) as exc:
            logger.warning("B站搜索请求失败: %s", exc)
            _BILI_SESSION = None
            continue
        if payload.get("code") == 0:
            return pick_video(payload)
        logger.warning("B站搜索返回异常 code=%s，重建会话重试", payload.get("code"))
        _BILI_SESSION = None
    return None


def sanitize_filename(title: str, max_bytes: int = 80) -> str:
    """清洗成安全的文件名：去掉非法字符、压缩空白、按字节截断"""
    name = _ILLEGAL.sub(" ", title or "").strip()
    name = re.sub(r"\s+", " ", name)
    name = name.strip(" .")
    if not name:
        name = "video"

    # 中文一个字符占 3 字节，按字节截断更贴近文件系统上限
    raw = name.encode("utf-8")
    if len(raw) > max_bytes:
        name = raw[:max_bytes].decode("utf-8", "ignore").strip(" .")
    return name


class _DownloadProgress:
    """把 yt-dlp 的分流下载进度折算成 0~1。

    视频和音频是两条流分开下的，yt-dlp 会让进度从 100% 跳回 0，
    所以按「第几条流」切成两段，避免进度条倒退。
    """

    def __init__(self, cb=None):
        self.cb = cb
        self.done_parts = 0

    def __call__(self, d: dict) -> None:
        if not self.cb:
            return
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            got = d.get("downloaded_bytes") or 0
            if total <= 0:
                return
            base = 0.0 if self.done_parts == 0 else 0.5
            self.cb(min(base + (got / total) * 0.5, 0.97))
        elif status == "finished":
            self.done_parts += 1
            self.cb(min(self.done_parts * 0.5, 0.97))


def _friendly_error(exc: Exception, platform: str) -> str:
    """把 yt-dlp 的英文异常翻译成用户能看懂的话"""
    msg = str(exc)
    low = msg.lower()

    if "unsupported url" in low:
        return "这个链接解析不了，可能是平台不支持或链接不完整"
    if "412" in low or "precondition failed" in low:
        return "平台风控拦截了请求（412），请稍后重试，或直接把视频存到本地再上传"
    if "sign in" in low or "login" in low:
        return "平台要求登录才能取流，请改用本地文件"
    if "cookies" in low or "dpapi" in low or "decrypt" in low:
        return "该平台需要登录，请选择本地视频文件。"
    if "private" in low:
        return "该视频是私密的，取不到内容"
    if "403" in low or "forbidden" in low:
        return "平台拒绝了请求（风控），请稍后重试或改用本地文件"
    if "404" in low or "not found" in low:
        return "视频不存在或已被删除"
    if "timed out" in low or "timeout" in low:
        return "下载超时，请检查网络后重试"
    if "unable to download" in low and platform == "douyin":
        return "抖音存在反爬限制，建议直接保存视频到本地再上传"
    return "链接解析失败，请检查链接或改用本地文件"


def _extract(url: str, opts: dict) -> dict:
    with yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False)


def download(url: str, progress_cb=None) -> Path:
    """下载链接对应的视频到 media/，返回本地路径。

    已经下过同名文件就直接复用，等于自带缓存。
    进度通过 progress_cb 汇报 0~1。
    """
    url = url.strip()
    platform = detect_platform(url)
    logger.info("开始解析公开链接（%s）", platform)

    probe_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "skip_download": True,
        "socket_timeout": 30,
    }

    try:
        info = _extract(url, probe_opts)
    except Exception as exc:
        raise RuntimeError(_friendly_error(exc, platform)) from None

    if info.get("_type") == "playlist":
        entries = [e for e in (info.get("entries") or []) if e]
        if not entries:
            raise RuntimeError("这个链接里没有可下载的视频")
        info = entries[0]

    title = info.get("title") or "video"
    duration = float(info.get("duration") or 0)
    target = MEDIA_DIR / f"{sanitize_filename(title)}.mp4"

    if target.exists():
        logger.info("命中已下载文件：%s", target.name)
        if progress_cb:
            progress_cb(1.0)
        return target

    ydl_opts = {
        # 优先 avc1(H.264)：B站同一清晰度常有 avc1/hevc/av1 多份，
        # 选 AV1 虽然码率低，但后续切片要再转 H.264，解码是纯软件路径，慢且耗 CPU。
        "format": (
            "bestvideo[height<=1080][vcodec^=avc1]+bestaudio/"
            "bestvideo[height<=1080]+bestaudio/"
            "best[height<=1080]/best"
        ),
        "merge_output_format": "mp4",
        "outtmpl": str(target.with_suffix("")) + ".%(ext)s",
        # imageio-ffmpeg 自带的二进制不叫 ffmpeg.exe，必须给完整路径
        "ffmpeg_location": str(FFMPEG),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "socket_timeout": 30,
        "retries": 3,
        "progress_hooks": [_DownloadProgress(progress_cb)],
    }

    logger.info("下载中：%s（约 %.0f 秒）", title, duration)
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
    except Exception as exc:
        raise RuntimeError(_friendly_error(exc, platform)) from exc

    if not target.exists():
        # 有的站点合并后可能是 mkv/flv，兜底找同名文件
        for cand in MEDIA_DIR.glob(f"{target.stem}.*"):
            if cand.is_file() and cand.suffix.lower() in {".mp4", ".mkv", ".webm", ".flv", ".m4a"}:
                target = cand
                break

    if not target.exists():
        raise RuntimeError("下载完成了但没找到文件，请检查 media/ 目录")

    if progress_cb:
        progress_cb(1.0)
    logger.info("下载完成：%s（%.1f MB）", target.name, target.stat().st_size / 1024 / 1024)
    return target
