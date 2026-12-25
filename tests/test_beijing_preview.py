import unittest
from unittest.mock import patch

from routes.beijing_preview import WalkingSnapshot, preview
from routes.check_beijing import locate


class Walk:
    source = "fixture"

    def query(self, start, end, mode, departure):
        minutes = 12 if "bj-lotus" in (start, end) else 8
        return dict(minutes=minutes, meters=minutes * 60, feeFen=0,
                    queriedAt="2026-12-23T10:00+08:00")


class Pilot(unittest.TestCase):
    def setUp(self):
        self.ctx = dict(owner="demo", tripId="p", at="2026-12-23T10:00+08:00",
                        use="walk", companions="solo", goals=["lettering"], wishIds=[])
        self.points = {"bj-wan", "bj-guang", "bj-lotus", "bj-silver"}
        self.provider = Walk()

    def run_case(self, enabled=False, minutes=55):
        ref = dict(owner="demo", hypothesisId="h", revision=1)
        memory = dict(ref, scope="this_trip", tripId="p", status="enabled", confirmed=True,
                      useScope="walk", companionScope="solo", evidenceIds=["fixture"])
        return preview(self.provider, self.points, self.ctx, [memory] if enabled else [],
                       [dict(ref, feature="craft", label="文创")], stay=15, buffer=10,
                       deadline=f"2026-12-23T10:{minutes}:00+08:00")

    @patch("routes.beijing_preview.time.sleep")
    def test_shared_snapshot(self, sleep):
        self.provider = WalkingSnapshot(self.provider)
        self.assertEqual(self.run_case()["suggestion"]["candidateId"], "bj-guang")
        choice = self.run_case(True)["suggestion"]
        self.assertEqual(choice["candidateId"], "bj-lotus")
        self.assertEqual(choice["route"]["status"], "unknown")
        self.assertEqual(choice["route"]["slack"], 6)
        self.assertEqual(sleep.call_count, 5)

    def test_deadline(self):
        self.assertEqual(self.run_case(True, 45)["suggestion"]["candidateId"], "bj-guang")
        self.assertIsNone(self.run_case(True, 40)["suggestion"])

    def test_limit_precedes_memory(self):
        self.ctx["maxDetour"] = 8
        result = self.run_case(True)
        self.assertEqual(result["suggestion"]["candidateId"], "bj-guang")
        self.assertEqual(result["trials"][1]["reason"], "detour_limit")
        self.ctx["maxDetour"] = False
        with self.assertRaises(ValueError):
            self.run_case()

    @patch("routes.beijing_preview.time.sleep")
    @patch("routes.beijing_preview.AmapWalking", return_value=Walk())
    def test_demo(self, provider, sleep):
        from routes.beijing_preview import demo
        result = demo(self.points, "fixture")
        self.assertEqual(result["extraWalkVsBefore"], 8)
        self.assertEqual(result["requests"], 5)
        self.assertEqual(result["status"], "preview_only")

    def test_missing(self):
        self.points.remove("bj-lotus")
        self.assertEqual(self.run_case(True)["suggestion"]["candidateId"], "bj-guang")
        self.points.remove("bj-wan")
        self.assertEqual(self.run_case()["reason"], "unmatched_anchor")

    def test_missing_direct(self):
        self.provider.query = lambda *args: {"reason": "timeout"}
        self.assertEqual(self.run_case()["reason"], "missing_baseline")

    @patch("routes.check_beijing.search")
    def test_district(self, search):
        row = dict(name="钟楼", adcode="110101", type="风景名胜", location="116.39,39.94")
        search.return_value = [dict(row, adcode="110102", location="116.38,39.94"), row]
        self.assertEqual(locate("北京钟楼", "fixture", district="110101")["lon"], 116.39)
