import unittest

from rebuild.contract import TaskRequest
from rebuild.r1_pipeline import build_candidates
from rebuild.ranking import rank


class RankingTests(unittest.TestCase):
    # Chinese paraphrases for regression; these are not a Stanford transcript.
    lines = ["董事会决定让我离开。", "我甚至想离开硅谷。", "后来我意识到自己仍然热爱工作。",
             "于是我决定重新开始。", "热爱工作一直支撑着我。"]

    def ranked(self, purpose, context="", topic="热爱工作"):
        segments = [dict(id=i, start=i*10, end=(i+1)*10, text=t) for i,t in enumerate(self.lines)]
        task = TaskRequest(source="fixture", topic=topic, purpose=purpose, context=context)
        return rank({"segments": segments, "candidates": build_candidates(segments, 60)}, task)

    def test_jobs_turn_and_quote(self):
        story = self.ranked("turning_point", topic="重新开始")[0]
        self.assertLess(story["first"], 3)
        self.assertGreaterEqual(story["last"], 3)
        quote = self.ranked("closing", "我已经讲了离开硅谷后来意识到重新开始")[0]
        self.assertEqual((quote["first"], quote["last"]), (4, 4))
        self.assertEqual(self.ranked("evidence", topic="量子物理"), [])

    def test_context_breaks_tie(self):
        self.lines = ["云计算推动教育。", "云计算推动医疗。"]
        self.assertEqual(self.ranked("closing", topic="云计算")[0]["first"], 0)
        picked = self.ranked("closing", "云计算推动教育", "云计算")[0]
        self.assertEqual(picked["first"], 1)
