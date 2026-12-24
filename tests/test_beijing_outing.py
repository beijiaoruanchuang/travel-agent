import unittest
from unittest.mock import patch

from routes.beijing_outing import demo, schedule, summary, REQUEST
from routes.providers import instant

NOW = instant("2026-12-24T13:00+08:00")


class OutingTests(unittest.TestCase):
    def test_request(self):
        start, end = schedule(REQUEST, NOW)
        self.assertEqual((start.day, start.hour, end.hour), (25, 14, 16))
        today = REQUEST.replace("明天", "今天")
        self.assertEqual(schedule(today, NOW)[0].day, 24)
        with self.assertRaisesRegex(ValueError, "departure_after_deadline"):
            schedule(today, end)
        with self.assertRaisesRegex(ValueError, "unsupported_request"):
            schedule(today + "必须去故宫", NOW)

    def run_demo(self, *, hour="四", missing=False, closed=False, intent=None):
        items = {"a": dict(place="样例书店", kind="bookstore", point={}, hoursDate="2026-12-25",
                           hours="08:00-13:00" if closed else None),
                 "b": dict(place="样例咖啡", kind="cafe", point={})}
        data = dict(items=items, anchors={"start": {}}, now=NOW, searchRows=2, searchErrors=[])
        with patch("routes.beijing_outing.discover", return_value=data), patch(
                "routes.beijing_outing.station", return_value={"crs": "GCJ-02"}), patch(
                "routes.beijing_outing.time.sleep"), patch("routes.beijing_outing.BeijingModes") as cls:
            provider = cls.return_value
            provider.source = "fixture"
            provider.errors = set()
            def choices(a, b, at, *, walking_only):
                self.assertEqual(walking_only, b != "station")
                if missing and b == "station":
                    return []
                duration = 35 if b == "station" else 5 if b == "b" else 9
                return [dict(mode="walk" if walking_only else "transit", minutes=duration,
                             walkMeters=300, meters=500, feeFen=0, lines=[], transfers=0,
                             queriedAt=NOW.isoformat())]
            provider.choices.side_effect = choices
            return demo("fixture", REQUEST.replace("四", hour), intent=intent)

    def test_hard_constraints_and_explicit_transport(self):
        intent = dict(day="明天", start="两点", deadline="四点", bookstore="must",
                      cafe="avoid", prefer="less_walk", unsupported=False)
        result = self.run_demo(intent=intent)
        self.assertEqual(len(result["trials"]), 1)
        self.assertEqual(result["comparisons"]["cafe"]["names"], ["万宁桥", "样例书店", "北京南站"])
        self.assertEqual(result["suggestion"]["decision"]["preference"], "less_walk")
        blocked = self.run_demo(closed=True, intent=intent)
        self.assertIsNone(blocked["suggestion"])
        self.assertIn("已保留必去要求", summary(blocked))

    def test_explicit_wish_outranks_simulated_memory(self):
        intent = dict(day="明天", start="14:10", deadline="16:30", bookstore="wish",
                      cafe="none", prefer="none", unsupported=False)
        result = self.run_demo(intent=intent)
        self.assertIn("样例书店", result["comparisons"]["cafe"]["names"])

    def test_memory_and_retraction(self):
        output = self.run_demo()
        self.assertEqual(len(output["trials"]), 5)
        self.assertEqual(output["suggestion"]["names"][1], "样例咖啡")
        self.assertEqual(output["comparisons"]["bookstore"]["names"][1], "样例书店")
        self.assertEqual(output["comparisons"]["revoked"], output["suggestion"])
        self.assertEqual(output["suggestion"]["route"]["slack"], 30)

    def test_no_return_no_recommendation(self):
        self.assertIsNone(self.run_demo(missing=True)["suggestion"])
        self.assertIsNone(self.run_demo(hour="三")["suggestion"])

    def test_summary_and_direct_return(self):
        with patch("routes.beijing_outing.schedule", return_value=(
                instant("2026-12-25T14:00+08:00"), instant("2026-12-25T15:10+08:00"))):
            result = self.run_demo()
        self.assertEqual(result["suggestion"]["reason"], "direct_return")
        self.assertIn("万宁桥 → 北京南站", summary(result))
        self.assertIn("模拟偏好", summary(result))
        self.assertIn("没有查到", summary(self.run_demo(missing=True)))

    def test_closure_precedes_memory(self):
        pick = self.run_demo(closed=True)["comparisons"]["bookstore"]
        self.assertEqual(pick["names"][1], "样例咖啡")
        self.assertFalse(pick["basis"])
