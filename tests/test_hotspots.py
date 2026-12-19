"""热点模块离线单测：不依赖网络，mock 掉 requests 与抓取流程。"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core import hotspots


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class DomainSafetyTests(unittest.TestCase):
    def test_accepts_subdomain_https(self):
        items = [{"url": "https://s.weibo.com/weibo?q=x", "mobileUrl": ""}]
        self.assertTrue(hotspots._domain_ok(items, "weibo.com"))

    def test_rejects_userinfo_spoof(self):
        items = [{"url": "https://weibo.com@evil.com/x"}]
        self.assertFalse(hotspots._domain_ok(items, "weibo.com"))

    def test_rejects_plain_http_and_foreign_host(self):
        self.assertFalse(hotspots._domain_ok([{"url": "http://s.weibo.com/x"}], "weibo.com"))
        self.assertFalse(hotspots._domain_ok([{"url": "https://evil.com/x"}], "weibo.com"))


class FetchTests(unittest.TestCase):
    @patch.object(hotspots.time, "sleep")
    @patch.object(hotspots.requests, "get")
    def test_dedup_keeps_best_rank_and_caps_top_n(self, get, _sleep):
        items = [{"title": "同题", "url": "https://s.weibo.com/a"}] * 3
        items += [{"title": f"话题{i}", "url": "https://s.weibo.com/b"} for i in range(30)]
        get.return_value = FakeResponse({"status": "success", "items": items})
        result = hotspots.fetch_platform("weibo")
        self.assertEqual(len(result), hotspots.TOP_N)
        self.assertEqual(result[0], {"rank": 1, "title": "同题", "url": "https://s.weibo.com/a"})

    @patch.object(hotspots.time, "sleep")
    @patch.object(hotspots.requests, "get")
    def test_bad_status_retries_then_gives_up(self, get, _sleep):
        get.return_value = FakeResponse({"status": "error"})
        self.assertIsNone(hotspots.fetch_platform("weibo", max_retries=1))
        self.assertEqual(get.call_count, 2)

    @patch.object(hotspots.time, "sleep")
    @patch.object(hotspots.requests, "get")
    def test_unsafe_domain_discards_platform(self, get, _sleep):
        get.return_value = FakeResponse({"status": "success", "items": [
            {"title": "伪装", "url": "https://weibo.com@evil.com/x"}]})
        self.assertIsNone(hotspots.fetch_platform("weibo"))


class StaleFallbackTests(unittest.TestCase):
    def test_all_failed_returns_disk_cache_marked_stale(self):
        old = {"updated": 1.0, "source": "live",
               "platforms": [{"id": "weibo", "name": "微博热搜",
                              "items": [{"rank": 1, "title": "旧热点", "url": ""}]}],
               "failed": []}
        with tempfile.TemporaryDirectory() as folder:
            cache = Path(folder) / "hotspots.json"
            cache.write_text(json.dumps(old, ensure_ascii=False), encoding="utf-8")
            empty = {"updated": 2.0, "source": "live", "platforms": [], "failed": []}
            with patch.object(hotspots, "CACHE_FILE", cache), \
                 patch.object(hotspots, "_memory", None), \
                 patch.object(hotspots, "_crawl", return_value=empty):
                data = hotspots.get_hotspots(refresh=True)
        self.assertEqual(data["source"], "stale")
        self.assertEqual(data["platforms"][0]["items"][0]["title"], "旧热点")
        self.assertTrue(data["failed"])


if __name__ == "__main__":
    unittest.main()
