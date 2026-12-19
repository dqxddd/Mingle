"""brief 解析与边界补齐的离线单测。"""
import unittest

from pydantic import ValidationError

from rebuild.brief import ORDINAL_ONLY, Pick, complete_enumeration, expected_count, ordinal_anchor


class PickRubricTests(unittest.TestCase):
    def test_four_dims_required(self):
        pick = Pick(first=0, last=1, evidence=0, reason="ok", hook=80, flow=70, value=90, trend=60)
        self.assertEqual(round((pick.hook + pick.flow + pick.value + pick.trend) / 4), 75)
        with self.assertRaises(ValidationError):
            Pick(first=0, last=1, evidence=0, reason="ok", score=80)

    def test_dims_out_of_range_rejected(self):
        with self.assertRaises(ValidationError):
            Pick(first=0, last=1, evidence=0, reason="ok", hook=101, flow=70, value=90, trend=60)


class ExpectedCountTests(unittest.TestCase):
    def test_chinese_numeral_enumeration(self):
        self.assertEqual(expected_count("九个办法分别是什么"), 9)
        self.assertEqual(expected_count("列出三种方法"), 3)
        self.assertEqual(expected_count("把这十个步骤都剪出来"), 10)

    def test_arabic_and_teens(self):
        self.assertEqual(expected_count("9个方法分别是什么"), 9)
        self.assertEqual(expected_count("十五个要点"), 15)

    def test_no_count_request(self):
        self.assertIsNone(expected_count("帮我找一句关于热爱工作的收尾"))
        self.assertIsNone(expected_count("剪一段30秒以内的片段"))

    def test_out_of_range(self):
        self.assertIsNone(expected_count("一百个方法"))


class OrdinalOnlyTests(unittest.TestCase):
    def test_matches_bare_ordinals(self):
        for text in ("第九", "那第五", "第八", "然后第一", "第三个"):
            self.assertTrue(ORDINAL_ONLY.fullmatch(text), text)

    def test_rejects_real_content(self):
        for text in ("第一就是不要把猜测当成事实", "第九 最后就是不要在脑子里反复跟人吵架", "热爱工作"):
            self.assertFalse(ORDINAL_ONLY.fullmatch(text), text)


class EnumerationTests(unittest.TestCase):
    segments = [
        dict(id=0, start=0, end=5, text="第一就是不要把猜测当成事实"),
        dict(id=1, start=5, end=10, text="那么第二就是不要提前经历痛苦"),
        dict(id=2, start=10, end=15, text="第一类就是你现在就立马可以做的"),
        dict(id=3, start=15, end=20, text="第二就是你需要等某个人"),
        dict(id=4, start=20, end=25, text="第三就是不要为所有人的情绪买单"),
    ]

    def test_anchor_skips_nested_subcategories(self):
        self.assertEqual(ordinal_anchor(self.segments, 1), 0)
        self.assertEqual(ordinal_anchor(self.segments, 2), 1)
        self.assertEqual(ordinal_anchor(self.segments, 3), 4)

    def test_drops_subitem_and_fills_missing_method(self):
        clips = [dict(id=0, first=0, last=0, start=0, end=5, duration=5,
                      title="第一", quote="", evidence_sentence_ids=[0], text="第一就是不要把猜测当成事实", reason=""),
                 dict(id=2, first=2, last=2, start=10, end=15, duration=5,
                      title="第一类", quote="", evidence_sentence_ids=[2], text="第一类就是你现在就立马可以做的", reason="")]
        result = complete_enumeration(self.segments, clips, 3)
        self.assertEqual([c["first"] for c in result], [0, 1, 4])
        self.assertIn("补齐", result[-1]["reason"])

    def test_bare_ordinal_extended_to_content(self):
        segments = [dict(id=0, start=0, end=1, text="第一"),
                      dict(id=1, start=1, end=6, text="就是不要把猜测当成事实")]
        result = complete_enumeration(segments, [], 1)
        self.assertEqual(result[0]["last"], 1)
        self.assertIn("不要把猜测当成事实", result[0]["text"])

    def test_short_fragment_tail_extended(self):
        segments = [dict(id=0, start=0, end=1, text="那第五"),
                      dict(id=1, start=1, end=2.5, text="就是相似"),
                      dict(id=2, start=2.5, end=6, text="别让自己一直处于这种待命的状态"),
                      dict(id=3, start=6, end=9, text="我发现现在很多人生活里")]
        result = complete_enumeration(segments, [], 5)
        fifth = next(c for c in result if c["first"] == 0)
        self.assertEqual(fifth["last"], 2)
        self.assertIn("待命的状态", fifth["text"])


if __name__ == "__main__":
    unittest.main()
