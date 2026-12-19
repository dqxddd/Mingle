"""ASS 卡拉OK字幕渲染的离线单测。"""
import unittest

from core.export import ass_subtitles


def seg(words=None, **kw):
    base = dict(id=0, start=0.0, end=4.0, text="热爱可抵岁月漫长")
    base.update(kw)
    if words is not None:
        base["words"] = words
    return base


class AssKaraokeTests(unittest.TestCase):
    def test_word_level_kf_tags(self):
        words = [dict(start=0.0, end=1.0, word="热爱"), dict(start=1.0, end=2.5, word="可抵"),
                 dict(start=2.5, end=4.0, word="岁月漫长")]
        out = ass_subtitles({"segments": [seg(words)]}, {"start": 0.0, "end": 4.0})
        self.assertIn("{\\kf100}热爱", out)
        self.assertIn("{\\kf150}可抵", out)
        self.assertIn("Dialogue: 0,0:00:00.00,0:00:04.00,Karaoke", out)

    def test_clip_relative_and_clamped(self):
        words = [dict(start=10.0, end=11.0, word="前半"), dict(start=11.0, end=13.0, word="后半")]
        out = ass_subtitles({"segments": [seg(words, start=10.0, end=13.0)]},
                            {"start": 11.0, "end": 13.0})
        self.assertNotIn("前半", out)
        self.assertIn("{\\kf200}后半", out)
        self.assertIn("0:00:00.00,0:00:02.00", out)

    def test_legacy_without_words_falls_back_to_line(self):
        out = ass_subtitles({"segments": [seg()]}, {"start": 0.0, "end": 4.0})
        self.assertNotIn("\\kf", out)
        self.assertIn("热爱可抵岁月漫长", out)

    def test_braces_escaped(self):
        out = ass_subtitles({"segments": [seg(text="说{你好}啊")]}, {"start": 0.0, "end": 4.0})
        self.assertIn("\\{你好\\}", out)

    def test_english_words_keep_spaces(self):
        words = [dict(start=0.0, end=1.0, word="hello"), dict(start=1.0, end=2.0, word="world")]
        out = ass_subtitles({"segments": [seg(words, text="hello world")]}, {"start": 0.0, "end": 2.0})
        self.assertIn("{\\kf100}hello {\\kf100}world", out)


if __name__ == "__main__":
    unittest.main()
