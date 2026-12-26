import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

from routes.agent_runtime import agent_type
from routes.outing_replay import demo_session
from routes.route_agent import RouteAgent
from routes.trip_cli import TripCommands
from routes.trip_store import TripStore


class RouteIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = agent_type()
        cls.Service = source.__enter__()
        cls.addClassCleanup(source.__exit__, None, None, None)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "trip.sqlite"
        self.store = TripStore(self.path)
        self.service = self.Service()
        self.clock = Mock(return_value=0)
        self.session = demo_session(clock=self.clock)
        self.agent = self.build()
        self.base = dict(owner="a", tripId="t", tripRevision=0, baseRevision=0)

    def build(self, **options):
        return RouteAgent.from_outing(self.service, self.store, self.session, "a", "t", **options)

    def suggest(self, op="p"):
        return self.agent.execute("suggest", dict(self.base, operationId=op))["data"]["proposal"]

    def confirm(self, proposal, **options):
        args = dict(self.base, operationId="save", adopt=True, acknowledgeUnknowns=True,
                    proposalId=proposal["proposalId"], confirmationId=proposal["confirmationId"])
        return self.agent.execute("revisePlan", {**args, **options})

    def test_agent_revision_and_persistent_replay(self):
        p = self.suggest()
        self.assertEqual(p["route"]["travelStatus"], "computed")
        self.assertEqual(p["budget"]["status"], "partial")
        self.assertIsNone(self.agent.current()["trip"])
        rev = self.agent.execute("revisePlan", dict(self.base, operationId="edit", proposalId=p["proposalId"],
                                 changes=[dict(op="remove", candidateId="museum")]))
        self.assertEqual(rev["data"]["delta"]["slackMinutes"], 30)
        updated = rev["data"]["proposal"]
        updated["route"]["order"].clear()
        saved = self.confirm(updated)
        self.assertEqual(saved["data"]["trip"]["order"], ["start", "books", "station"])
        self.assertEqual(saved["data"]["trip"]["status"], "planned")
        self.assertEqual(self.service.revision, 0)
        self.agent = self.build()
        self.assertEqual(self.confirm(updated), saved)
        with self.assertRaisesRegex(ValueError, "OPERATION_ID_REUSED"):
            self.confirm(p)
        result = subprocess.check_output([sys.executable, "-X", "utf8", "-m", "routes.trip_cli",
                                          "--trip-db", str(self.path), "--owner", "a", "--trip-id", "t"])
        self.assertEqual(json.loads(result)["trip"], saved["data"]["trip"])
        self.assertIsNone(self.store.read("other", "t")["trip"])

    def test_reject_forgery_missing_confirmation_and_expiry(self):
        p = self.suggest()
        for override in (dict(confirmationId="fake"), dict(acknowledgeUnknowns=False),
                         dict(changes=[dict(op="remove", candidateId="books")]), dict(owner="b")):
            with self.assertRaises(ValueError):
                self.confirm(p, **override)
        self.clock.return_value = 600
        with self.assertRaisesRegex(ValueError, "STALE_OUTING"):
            self.confirm(p)
        self.assertEqual(self.agent.current()["revision"], 0)

    def test_stale_outing_and_memory(self):
        p = self.suggest()
        self.session.edit("少走路", 0, "walk")
        with self.assertRaisesRegex(ValueError, "STALE_OUTING"):
            self.confirm(p)
        self.agent = self.build()
        p = self.suggest("p2")
        self.service.execute("capture", dict(operationId="capture", owner="a", baseRevision=0,
                             sourceType="text", rawText="合成测试"))
        with self.assertRaisesRegex(ValueError, "MEMORY_REVISION_CONFLICT"):
            self.confirm(p)

    def test_atomic_writers_and_undo(self):
        other = RouteAgent.from_outing(self.Service(), TripStore(self.path), self.session, "a", "t")
        p = self.suggest()
        self.agent, first = other, self.agent
        q = self.suggest("other")
        self.confirm(q, operationId="other-save")
        self.agent = first
        with self.assertRaisesRegex(ValueError, "TRIP_REVISION_CONFLICT"):
            self.confirm(p)
        args = dict(self.base, operationId="undo", tripRevision=1, target="other-save")
        restored = self.agent.execute("undoTrip", args)
        self.assertEqual(restored, self.agent.execute("undoTrip", args))
        self.assertEqual(self.agent.current()["revision"], 2)
        self.assertIsNone(self.agent.current()["trip"])

    def test_reopen_reprice_revise_adopt(self):
        self.confirm(self.suggest())
        fresh = Mock(return_value=self.agent.factory())
        self.agent = RouteAgent.reopen(self.Service(), TripStore(self.path), "a", "t", fresh)
        self.base["tripRevision"] = 1
        p = self.suggest("reopened")
        revised = self.agent.execute("revisePlan", dict(self.base, operationId="revised", proposalId=p["proposalId"],
                                     changes=[dict(op="remove", candidateId="museum")]))
        self.confirm(revised["data"]["proposal"], operationId="save-again")
        self.assertEqual(fresh.call_count, 2)
        self.assertEqual(self.agent.current()["revision"], 2)
        self.assertEqual(self.agent.current()["trip"]["order"], ["start", "books", "station"])

    def test_no_sensitive_data_saved(self):
        self.agent.plan["stops"][1]["privateNote"] = "sensitive"
        self.confirm(self.suggest())
        self.assertNotIn("sensitive", json.dumps(self.agent.current()))

    def test_hard_budget_over_limit(self):
        original = self.session.provider.choices
        self.session.provider.choices = lambda *a, **kw: [dict(v, feeFen=100) for v in original(*a, **kw)]
        self.agent = self.build(budget_fen=50, fees=dict(books=100, museum=200))
        p = self.suggest()
        self.assertEqual(p["budget"]["status"], "over")
        with self.assertRaises(ValueError):
            self.confirm(p)

    def test_unpriced_hard_cap_and_missing_legs(self):
        self.agent = self.build(budget_fen=500)
        p = self.suggest()
        self.assertEqual(p["route"]["status"], "blocked")
        with self.assertRaises(ValueError):
            self.confirm(p)
        self.session.provider.choices = Mock(return_value=[])
        self.agent = self.build()
        with self.assertRaises(ValueError):
            self.confirm(self.suggest("missing"))
        self.assertIsNone(self.agent.current()["trip"])

    def test_priced_cap(self):
        original = self.session.provider.choices
        self.session.provider.choices = lambda *a, **kw: [dict(v, feeFen=100) for v in original(*a, **kw)]
        self.agent = self.build(budget_fen=1000, fees=dict(books=100, museum=200))
        p = self.suggest()
        self.assertEqual(p["budget"]["remainingFen"], 400)
        self.assertEqual(p["budget"]["status"], "within")
        self.assertTrue(self.confirm(p)["data"]["adopted"])

    def test_protected_and_unknown_stops(self):
        p = self.suggest()
        with self.assertRaises(Exception) as rejected:
            self.agent.execute("revisePlan", dict(self.base, operationId="bad", proposalId=p["proposalId"],
                               changes=[dict(op="remove", candidateId="books")]))
        self.assertEqual(rejected.exception.code, "LOCKED_STOP")
        with self.assertRaisesRegex(ValueError, "INVALID_ROUTE_STOP"):
            self.agent.execute("suggest", dict(self.base, operationId="fake",
                               candidates=[dict(candidateId="unknown", place="冒名站点")]))

    def test_commands_save_second_version_and_revert(self):
        cli = TripCommands(self.service, self.store, self.session, "a", "t")
        cli.run("采纳行程")
        cli.run("确认采纳")
        self.session.edit("不去博物馆了", 0, "skip")
        cli.run("采纳行程")
        self.assertNotIn("乙博物馆", cli.run("确认采纳"))
        self.assertIn("乙博物馆", cli.run("撤销采纳"))
        self.assertEqual(self.agent.current()["revision"], 3)
