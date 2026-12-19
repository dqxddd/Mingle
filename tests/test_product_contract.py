import unittest

from pydantic import ValidationError

from rebuild.contract import ClipCandidate, LocalScores, TaskRequest


class ProductContractTests(unittest.TestCase):
    def test_task_request_captures_creator_context(self) -> None:
        request = TaskRequest(
            source="interview.mp4",
            topic="失败后重新开始",
            purpose="closing",
            context="前文已经讲完被解雇的背景",
        )

        self.assertEqual(request.purpose, "closing")
        self.assertTrue(request.context.startswith("前文"))

    def test_task_request_rejects_invalid_purpose(self) -> None:
        with self.assertRaises(ValidationError):
            TaskRequest(source="interview.mp4", topic="失败", purpose="random")

    def test_clip_candidate_exposes_duration_from_boundaries(self) -> None:
        clip = ClipCandidate(
            id=3,
            start=12.4,
            end=48.9,
            first=1, last=3,
            text="从失败走向重新开始。",
            scores=LocalScores(
                topic_relevance=0.9,
                task_fit=0.8,
                completeness=0.9,
                total=0.89,
                story=0.95,
            ),
        )

        self.assertEqual(clip.duration, 36.5)


if __name__ == "__main__":
    unittest.main()
