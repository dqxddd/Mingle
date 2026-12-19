"""每日热点抓取：NewsNow 聚合 API 的多平台热榜。

设计参考 TrendRadar 的 crawler/fetcher.py，并做三点扩展：
1. ThreadPoolExecutor 并发抓取多平台，请求前随机错峰，避免同一瞬间打满接口；
2. 失败随机退避重试（base + 递增抖动），单平台失败不影响其他平台；
3. 结果落盘缓存，断网时降级返回旧数据并明确标注 stale，答辩现场网络异常也有内容可展示。

安全：对返回链接做 HTTPS + 域名白名单校验（urlparse 取 hostname，
防 userinfo 伪装），校验不过的平台整批丢弃，不进入前端。
"""
from __future__ import annotations

import json
import logging
import random
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlparse

import requests

from config import BASE_DIR

logger = logging.getLogger(__name__)

API_URL = "https://newsnow.busiyi.world/api/s"
HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
}

# id → (展示名, 链接域名白名单)
PLATFORMS: dict[str, tuple[str, str]] = {
    "weibo": ("微博热搜", "weibo.com"),
    "zhihu": ("知乎热榜", "zhihu.com"),
    "douyin": ("抖音热点", "douyin.com"),
    "baidu": ("百度热搜", "baidu.com"),
    "bilibili-hot-search": ("B站热搜", "bilibili.com"),
    "toutiao": ("今日头条", "toutiao.com"),
}
PLATFORMS_NAMES = [name for name, _ in PLATFORMS.values()]
TOP_N = 15
TTL_SECONDS = 600
CACHE_FILE = BASE_DIR / ".local" / "hotspots.json"

_lock = threading.Lock()          # 只保护 _memory 的读写
_crawl_lock = threading.Lock()    # 保证同一时刻只有一次抓取
_memory: dict | None = None


def _domain_ok(items: list[dict], expected: str) -> bool:
    for item in items:
        for field in ("url", "mobileUrl"):
            url = item.get(field) or ""
            if not url:
                continue
            parsed = urlparse(url)
            host = (parsed.hostname or "").lower()
            if parsed.scheme != "https" or not (host == expected or host.endswith("." + expected)):
                logger.warning("热点域名校验失败: %s 出现 %s，整批丢弃", expected, url)
                return False
    return True


def fetch_platform(pid: str, max_retries: int = 2) -> list[dict] | None:
    """抓单个平台热榜，随机退避重试；彻底失败返回 None。"""
    name, domain = PLATFORMS[pid]
    time.sleep(random.uniform(0.05, 0.4))  # 并发错峰
    for attempt in range(max_retries + 1):
        try:
            resp = requests.get(f"{API_URL}?id={pid}&latest", headers=HEADERS, timeout=8)
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") not in ("success", "cache"):
                raise ValueError(f"响应状态异常: {data.get('status')}")
            items = data.get("items", [])
            if not _domain_ok(items, domain):
                return None
            merged: dict[str, dict] = {}
            for rank, item in enumerate(items, 1):
                title = str(item.get("title") or "").strip()
                if not title:
                    continue
                if title in merged:
                    continue  # 同题多条只留最高排名
                merged[title] = {"rank": rank, "title": title, "url": item.get("url") or ""}
                for field in ("summary", "description", "desc"):
                    summary = item.get(field)
                    if isinstance(summary, str) and summary.strip() and summary.strip() != title:
                        merged[title]["summary"] = summary.strip()[:400]
                        break
                if len(merged) >= TOP_N:
                    break
            logger.info("热点抓取成功: %s（%s，%d 条）", name, data["status"], len(merged))
            return list(merged.values())
        except Exception as exc:
            if attempt < max_retries:
                wait = random.uniform(1.5, 3.0) + attempt * random.uniform(0.5, 1.5)
                logger.warning("热点抓取失败 %s: %s，%.1f 秒后重试", name, exc, wait)
                time.sleep(wait)
            else:
                logger.warning("热点抓取放弃 %s: %s", name, exc)
    return None


def _crawl() -> dict:
    results: dict[str, list[dict]] = {}
    failed: list[str] = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {pid: pool.submit(fetch_platform, pid) for pid in PLATFORMS}
        for pid, future in futures.items():
            items = future.result()
            if items:
                results[pid] = items
            else:
                failed.append(PLATFORMS[pid][0])
    return {
        "updated": time.time(),
        "source": "live",
        "platforms": [{"id": pid, "name": PLATFORMS[pid][0], "items": items}
                      for pid, items in results.items()],
        "failed": failed,
    }


def _load_disk() -> dict | None:
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        if data.get("platforms"):
            return data
    except (OSError, ValueError):
        pass
    return None


def get_hotspots(refresh: bool = False) -> dict:
    """TTL 内直接回内存缓存；过期或 refresh 时并发重抓。

    全部平台失败时降级：内存/磁盘旧数据标 stale 返回，一条都没有才返回空。

    抓取本身要几秒到几十秒，不能拿着 _lock 去抓：那样所有并发请求
    都排队等它，一个慢请求就把整个热榜接口堵死。
    现在 _lock 只护内存，抓取用另一把锁做 single-flight：
    后来的请求等的是同一份结果，不会重复打接口。
    """
    global _memory
    started = time.time()
    with _lock:
        if not refresh and _memory and started - _memory["updated"] < TTL_SECONDS:
            return {**_memory, "source": "cache"}

    with _crawl_lock:
        with _lock:
            # 等锁期间可能已经有别的请求抓完了，直接用它的结果
            if _memory and _memory["updated"] >= started:
                return {**_memory, "source": "cache"}
        data = _crawl()
        if data["platforms"]:
            with _lock:
                _memory = data
            try:
                CACHE_FILE.parent.mkdir(parents=True, exist_ok=True)
                CACHE_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            except OSError as exc:
                logger.warning("热点缓存落盘失败: %s", exc)
            return data
        with _lock:
            stale = _memory
        stale = stale or _load_disk()
        if stale:
            logger.warning("热榜全部抓取失败，降级返回旧缓存")
            return {**stale, "source": "stale", "failed": list(PLATFORMS_NAMES)}
        return data
