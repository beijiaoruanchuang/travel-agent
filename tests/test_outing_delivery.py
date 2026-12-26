import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import Mock, patch

from routes.multiday import optimize
from routes.outing_chat import OutingSession
from routes.outing_memory import AgentMemory
from routes.outing_replay import demo_session, DemoTransport
from routes.outing_semantics import interpret
from routes.providers import instant
from routes.public_reviews import public_reviews
from routes.transit import BeijingModes


def memory(feature):
    service = Mock(revision=1)
    link = dict(hypothesisId="h", revision=1, owner="u", feature=feature)
    service.get.return_value = dict(link, status="enabled", confirmed=True, scope="this_trip", tripId="t",
                                    useScope="outing", companionScope="solo", evidenceIds=["e"])
    return AgentMemory(service, "u", "t", lambda: [link])


class Delivery(unittest.TestCase):
    def test_prefer_first_when_leg_costs_equal(self):
        s = demo_session(memory=memory("museum"))
        self.assertEqual(s.current()["suggestion"]["names"][1], "乙博物馆")
        self.assertEqual(s.edit("朋友也来", 0, "a")["suggestion"]["names"][1], "甲书店")

    def test_web_warning_without_raw_text(self):
        from routes.outing_evidence import web_notes
        v = dict(web=dict(status="review_required", leads=[dict(identity="name_address", recency="recent",
                 date="2026-12-24", url="https://example.org", features=["closure"], text="raw")]),
                 sources=dict(verify=["closure"]))
        output = list(web_notes(v))
        self.assertIn("营业状态", str(output))
        self.assertNotIn("raw", str(output))

    @patch("routes.outing_semantics.silicon_json")
    def test_propose_confirm_and_privacy(self, model):
        model.return_value = dict(edits=[dict(op="stay", stop=1, value=35),
                                         dict(op="walk", stop=0, value=0)])
        session = demo_session(follow_model="fixture")
        with self.assertRaisesRegex(ValueError, "确认修改"):
            session.edit("甲书店我想多看看，待个35分钟吧，腿酸了", 0, "a")
        self.assertNotIn("甲书店", str(model.call_args.args[-1]))
        self.assertEqual(session.revision, 0)
        pick = session.edit("确认修改", 0, "b")["suggestion"]
        self.assertEqual(pick["decision"]["preference"], "less_walk")
        self.assertEqual(pick["route"]["timeline"][0]["stay"], 35)
        with self.assertRaises(ValueError):
            session.edit("确认修改", 1, "c")
        model.assert_called_once()

    @patch("routes.outing_semantics.silicon_json")
    def test_model_cannot_invent_or_cancel(self, call):
        pick = demo_session().current()["suggestion"]
        for op in ("stay", "cancel", "undo", "finish"):
            call.return_value = dict(edits=[dict(op=op, stop=1, value=60)])
            with self.assertRaises(ValueError):
                interpret("我想再看看", pick, "fixture")
        call.reset_mock()
        with self.assertRaises(ValueError):
            interpret("我家在这附近", pick, "fixture")
        call.assert_not_called()

    def test_reserve_preference_and_withdrawal(self):
        mem = memory("coin_history")
        discovery = dict(items={"a": dict(place="甲馆", kind="museum")},
                         reserves={"b": dict(place="中国钱币博物馆", district="西城区",
                                              address="西交民巷17号", kind="museum")},
                         rail=True, now=instant("2026-12-24T13:00+08:00"))
        intent = dict(day="明天", start="两点", deadline="五点", museum="must", prefer="none")
        session = OutingSession(discovery, intent, DemoTransport(), memory=mem)
        picked = session.current()["suggestion"]
        self.assertEqual(picked["visits"][0]["sourceId"], "b")
        self.assertEqual(picked["visits"][0]["sources"]["historicalReviews"], 2)
        self.assertEqual(picked["basis"][0]["feature"], "coin_history")
        self.assertEqual(session.edit("朋友也来", 0, "a")["suggestion"]["visits"][0]["sourceId"], "a")
        session.edit("撤销", 1, "b")
        mem.service.revision = 2
        mem.service.get.return_value["status"] = "disabled"
        self.assertEqual(session.current()["suggestion"]["visits"][0]["sourceId"], "a")

    def test_booking_protected_even_when_companion_changes(self):
        mem = memory("coin_history")
        discovery = dict(items={"a": dict(place="甲馆", kind="museum")},
                         reserves={"b": dict(place="中国钱币博物馆", district="西城区",
                                              address="西交民巷17号", kind="museum")},
                         rail=True, now=instant("2026-12-24T13:00+08:00"))
        session = OutingSession(discovery, dict(day="明天", start="两点", deadline="五点",
                                museum="must", prefer="none"), DemoTransport(), memory=mem)
        session.edit("博物馆预约14:20", 0, "a")
        result = session.edit("朋友也来", 1, "b")
        self.assertEqual(result["suggestion"]["visits"][0]["sourceId"], "b")

    def test_wrong_address_and_future_posts(self):
        park = dict(place="景山公园", district="西城区", address="景山西街44号")
        self.assertFalse(public_reviews(park, date(2026, 1, 1)))
        self.assertEqual(len(public_reviews(park, date(2026, 12, 2))), 1)
        self.assertFalse(public_reviews(dict(park, address="另一家"), date(2026, 12, 26)))

    @patch("routes.transit.time.sleep")
    def test_retry_and_cache(self, sleep):
        point = dict(crs="GCJ-02", lon=116.4, lat=39.9)
        provider = BeijingModes(dict(a=point, b=point), "fixture", limit=2)
        provider.walk.query = Mock(side_effect=[dict(reason="timeout"), dict(meters=110, minutes=2)])
        for _ in range(2):
            self.assertTrue(provider.choices("a", "b", instant("2026-12-24T14:00+08:00"), walking_only=True))
        self.assertEqual((provider.retries, provider.hits), (1, 1))
        self.assertFalse(provider.errors)


class Days(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).resolve().parents[1] / "test-fixtures" / "route-multiday.json"
        self.data = json.loads(path.read_text(encoding="utf8"))

    def test_budget_trade(self):
        low = optimize(self.data)
        self.assertEqual(low["spentFen"], 19500)
        self.assertEqual(low["days"][0]["steps"][0]["destination"], "park")
        high = optimize(dict(self.data, budgetFen=23000))
        self.assertEqual(high["days"][0]["steps"][0]["destination"], "gallery")
        self.assertEqual(high["spentFen"], 22500)

    def test_unpriced_or_missed_train(self):
        train = next(x for x in self.data["legs"] if x["mode"] == "rail")
        train["feeFen"] = None
        self.assertEqual(optimize(self.data)["status"], "blocked")
        train["feeFen"] = 3000
        train["buffer"] = 61
        self.assertEqual(optimize(self.data)["status"], "blocked")

    def test_memory_tie_break(self):
        self.data["days"][0]["visits"][1].update(value=3, feeFen=1000)
        out = optimize(self.data, memory=memory("gallery"))
        self.assertEqual(out["days"][0]["steps"][0]["matched"], ["gallery"])

    def test_invalid_overnight_or_booking(self):
        self.data["days"][1]["visits"][0]["appointment"] = ["2026-12-28T10:00+08:00",
                                                           "2026-12-28T11:30+08:00"]
        self.assertEqual(optimize(self.data)["status"], "blocked")
        self.data["days"][1]["from"] = "teleport"
        with self.assertRaises(ValueError):
            optimize(self.data)
