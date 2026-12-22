import json
import unittest
from pathlib import Path

from memory import visits
from creative import guide
from routes import remaining_minutes
from video import storyboard


class Flow(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "test-fixtures/trip.json"
        self.trip = json.loads(path.read_text(encoding="utf-8"))

    def test_public_fields(self):
        self.assertEqual(guide(visits(self.trip)), [
            {"place": "湖边书屋", "tip": "傍晚窗边光线很好"}])

    def test_private_story(self):
        shots = storyboard(visits(self.trip))
        self.assertEqual([s["assetId"] for s in shots], ["photo1", "photo3"])

    def test_missing_evidence(self):
        self.trip["assets"] = []
        with self.assertRaises(ValueError):
            visits(self.trip)

    def test_duplicate(self):
        self.trip["episodes"].append(self.trip["episodes"][0])
        with self.assertRaises(ValueError):
            visits(self.trip)

    def test_overrun(self):
        self.assertEqual(remaining_minutes([20, 45], [15], 70), -10)

    def test_unknown_leg(self):
        with self.assertRaises(ValueError):
            remaining_minutes([20, 45], [], 70)

    def test_text_only_visit_is_not_a_video_shot(self):
        self.trip["episodes"][0]["assetId"] = None
        events = visits(self.trip)
        self.assertEqual(len(events), 2)
        self.assertEqual([s["assetId"] for s in storyboard(events)], ["photo3"])

    def test_missing_permission_and_structured_text_are_not_shared(self):
        event = self.trip["episodes"][0]
        del event["share"]
        self.assertEqual(guide([event]), [])
        event.update(share=True, tip={"privateNote": "hidden"})
        self.assertEqual(guide([event]), [])

    def test_invalid_contract(self):
        for key, value in [("version", True), ("assets", [None])]:
            with self.assertRaises(ValueError):
                visits({**self.trip, key: value})
