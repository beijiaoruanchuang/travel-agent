import json
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from routes.multiday import optimize
from routes.outing_chat import OutingSession
from routes.providers import instant
from routes.public_reviews import REVIEWS, public_reviews
from routes.route_risks import forecast
from routes.trip_cli import TripCommands, summary
from routes.trip_store import TripStore
from test_outing_chat import Snapshot


class Dated(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((Path(__file__).resolve().parents[1] /
                                "test-fixtures/route-multiday.json").read_text(encoding="utf8"))
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.sqlite"
        self.service = Mock(revision=2)
        self.scope = dict(owner="u", tripId="t", baseRevision=2, tripRevision=0)
        self.clock = Mock(return_value=0)
        self.agent = TripCommands.multiday(self.service, TripStore(self.path), "u", "t",
                                           self.data, clock=self.clock)

    def propose(self):
        return self.agent.execute("suggest", dict(self.scope, operationId="p"))["data"]["proposal"]

    def confirm(self, proposal):
        return self.agent.execute("revisePlan", dict(self.scope, operationId="c", adopt=True,
                                  proposalId=proposal["proposalId"], confirmationId=proposal["confirmationId"]))

    def test_adopt_replay_read_undo(self):
        p = self.propose()
        self.assertIsNone(self.agent.current()["trip"])
        self.assertEqual(p["route"]["spentFen"], 19500)
        r = self.agent.execute("revisePlan", dict(self.scope, operationId="b", budgetFen=23000,
                               proposalId=p["proposalId"]))["data"]["proposal"]
        with self.assertRaises(ValueError):
            self.confirm(p)
        saved = self.confirm(r)
        self.assertEqual(saved, self.confirm(r))
        reopened = TripStore(self.path).read("u", "t")
        self.assertIn("2 天", summary(reopened))
        self.assertEqual(reopened["trip"]["route"]["spentFen"], 22500)
        self.assertEqual(reopened["trip"]["route"]["status"], "planned")
        self.assertIsNone(self.agent.store.read("other", "t")["trip"])
        self.agent.execute("undoTrip", dict(self.scope, tripRevision=1, operationId="u", target="c"))
        self.assertIsNone(self.agent.current()["trip"])

    def test_expiry_and_revision(self):
        p = self.propose()
        self.clock.return_value = 301
        with self.assertRaises(ValueError):
            self.confirm(p)
        self.clock.return_value = 1
        self.service.revision += 1
        with self.assertRaises(ValueError):
            self.confirm(p)
        self.assertEqual(self.agent.current()["revision"], 0)

    def test_restore_budget_and_protect_locks(self):
        p = self.propose()
        r = self.agent.execute("revisePlan", dict(self.scope, operationId="b", budgetFen=23000,
                               proposalId=p["proposalId"]))["data"]["proposal"]
        self.confirm(r)
        reopened = TripCommands.multiday(self.service, TripStore(self.path), "u", "t", self.data)
        request = dict(self.scope, tripRevision=1, operationId="reopen")
        self.assertEqual(reopened.execute("suggest", request)["data"]["proposal"]["route"]["budgetFen"], 23000)
        reopened.data["required"] = []
        with self.assertRaisesRegex(ValueError, "LOCKS_CHANGED"):
            reopened.execute("suggest", dict(request, operationId="again"))

    def test_blocked_unpriced_and_scope(self):
        with self.assertRaises(ValueError):
            self.agent.execute("suggest", dict(self.scope, owner="x", operationId="p"))
        self.agent.data["days"][1]["visits"][0]["feeFen"] = None
        p = self.propose()
        self.assertEqual(p["route"]["status"], "blocked")
        with self.assertRaises(ValueError):
            self.confirm(p)

    def test_cannot_edit_preview_to_change_price(self):
        p = self.propose()
        p["route"]["spentFen"] = 0
        with self.assertRaises(ValueError):
            self.confirm(dict(p, confirmationId="fake"))
        self.assertEqual(self.confirm(p)["data"]["trip"]["route"]["spentFen"], 19500)

    def test_move_respects_booking(self):
        v = self.agent.data["days"][1]["visits"][0]
        v["appointment"] = ["2026-12-28T12:00+08:00", "2026-12-28T16:00+08:00"]
        p = self.propose()
        with self.assertRaisesRegex(ValueError, "LOCKED"):
            self.agent.execute("revisePlan", dict(self.scope, operationId="m", proposalId=p["proposalId"],
                               move=dict(id=v["id"], date="2026-12-27")))

    def test_move_to_dated_option(self):
        day = self.agent.data["days"][0]
        p = self.propose()
        result = self.agent.execute("revisePlan", dict(self.scope, operationId="m", budgetFen=23000,
                                    proposalId=p["proposalId"], move=dict(id="park", date=day["start"][:10])))
        self.assertEqual(result["data"]["proposal"]["route"]["days"][0]["steps"][0]["destination"], "park")

    def test_connection_risk(self):
        next(l for l in self.data["legs"] if l["mode"] == "rail")["buffer"] = 55
        risk = optimize(self.data)["days"][1]["risk"]
        self.assertEqual(risk["critical"]["kind"], "connection")
        self.assertEqual(risk["critical"]["lateBy"]["10"], 5)

    def test_live_reprice_requires_review(self):
        leg = self.agent.data["legs"].pop(0)
        station = (leg["from"], leg["to"])
        provider = Mock(source="fixture", errors=set())
        provider.choices.side_effect = lambda a, b, at: [leg] if (a, b) == station else []
        self.agent.factory = lambda: provider
        p = self.propose()
        leg["minutes"] += 2
        with self.assertRaisesRegex(ValueError, "ROUTE_CHANGED"):
            self.confirm(p)
        self.assertIsNone(self.agent.current()["trip"])


class Experience(unittest.TestCase):
    def setUp(self):
        park = dict(place="景山公园", district="西城区", address="景山西街44号", kind="park")
        other = dict(park, place="北海公园", address="文津街1号")
        discovery = dict(items={"a": park}, reserves={"b": dict(other, address="其他路"), "c": other},
                         now=instant("2026-12-26T13:00+08:00"), rail=True)
        intent = dict(day="明天", start="两点", deadline="五点", origin="起点", destination="终点",
                      park="wish", cafe="avoid", prefer="none")
        self.session = OutingSession(discovery, intent, Snapshot())
        self.edit = "景山公园不去了，还是想看古建筑"

    def test_substitute_with_proof_and_undo(self):
        reply = self.session.edit(self.edit, 0, "e")
        self.assertEqual(reply["suggestion"]["visits"][0]["sourceId"], "c")
        self.assertIn("白塔", reply["substitution"]["evidence"]["activity"])
        self.assertTrue(reply["suggestion"]["visits"][0]["reviews"])
        self.assertEqual(self.session.edit("撤销", 1, "undo")["suggestion"]["visits"][0]["sourceId"], "a")

    def test_missing_leg_and_wrong_branch(self):
        self.session.provider.block = "c"
        with self.assertRaisesRegex(ValueError, "保留原方案"):
            self.session.edit(self.edit, 0, "e")
        self.assertEqual(self.session.revision, 0)

    def test_lookup_after_local_miss(self):
        item = self.session.catalog.pop("c")
        self.session.locate = Mock(side_effect=lambda name: dict(item, id="map", point={})
                                   if name == "北海公园" else {"reason": "ambiguous"})
        self.session.provider.add_point = Mock()
        reply = self.session.edit(self.edit, 0, "map")
        self.assertEqual(reply["substitution"]["replacement"], "北海公园")
        self.session.provider.add_point.assert_called_once_with("poi-map", {})
        self.assertEqual(self.session.locate.call_args_list[0].args, ("北海公园",))

    def test_booking_protection(self):
        self.session.state["bookings"]["a"] = ()
        with self.assertRaisesRegex(ValueError, "锁定"):
            self.session.edit(self.edit, 0, "e")

    def test_keep_photo_goal(self):
        self.session.catalog["a"], self.session.catalog["c"] = self.session.catalog["c"], self.session.catalog["a"]
        self.session.state["pick"] = self.session._plan(self.session.state)
        reply = self.session.edit("北海公园不去了，合照还想拍", 0, "photo")
        self.assertEqual(reply["substitution"]["evidence"]["feature"], "photos")
        self.assertEqual(reply["substitution"]["replacement"], "景山公园")

    def test_risk_wait_and_return(self):
        route = self.session.current()["suggestion"]["route"]
        self.assertEqual(route["risk"]["critical"]["kind"], "return")
        first = route["timeline"][0]
        first["wait"] = 15
        stops = [dict(stopId="a", appointment=first["begin"]), dict(stopId=route["order"][-1])]
        critical = forecast(route, stops)["critical"]
        self.assertEqual(critical["kind"], "appointment")
        self.assertEqual(critical["lateBy"], {"10": 0, "20": 5, "30": 15})
        self.assertEqual(forecast({"slack": None}, [])["level"], "unknown")

    def test_review_dates_and_branch(self):
        self.assertGreaterEqual(len(REVIEWS), 7)
        item = self.session.catalog["c"]
        self.assertFalse(public_reviews(item, date(2025, 1, 1)))
        self.assertFalse(public_reviews(self.session.catalog["b"], date(2026, 12, 26)))
        self.assertTrue(public_reviews(item, date(2027, 12, 26))[0]["historical"])
