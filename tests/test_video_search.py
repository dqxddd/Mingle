"""B站搜索结果解析的离线单测。"""
import unittest

from core.downloader import pick_video


class PickVideoTests(unittest.TestCase):
    def test_strips_highlight_tags_and_builds_url(self):
        payload = {"code": 0, "data": {"result": [
            {"bvid": "BV1xx411c7mD", "title": '停止<em class="keyword">精神内耗</em>的9个方法',
             "duration": "38:39"}]}}
        video = pick_video(payload)
        self.assertEqual(video["title"], "停止精神内耗的9个方法")
        self.assertEqual(video["url"], "https://www.bilibili.com/video/BV1xx411c7mD")
        self.assertEqual(video["duration"], "38:39")

    def test_skips_entries_without_bvid(self):
        payload = {"data": {"result": [{"title": "广告"}, {"bvid": "BV2", "title": "正片"}]}}
        self.assertEqual(pick_video(payload)["url"], "https://www.bilibili.com/video/BV2")

    def test_empty_results(self):
        self.assertIsNone(pick_video({"code": 0, "data": {"result": []}}))
        self.assertIsNone(pick_video({"code": -412}))


if __name__ == "__main__":
    unittest.main()
