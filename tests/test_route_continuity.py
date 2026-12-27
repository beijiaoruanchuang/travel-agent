import unittest
from unittest.mock import Mock, patch

import test_route_p1 as p1
from routes.outing_chat import OutingSession
from routes.recall_index import RecallIndex
from routes.web_evidence import SOURCES, probe
from routes.trip_cli import TripCommands
from routes.trip_store import TripStore


class Overnight(unittest.TestCase):
    def setUp(self):
        self.case = p1.Dated()
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        self.case.confirm(self.case.propose())
        self.agent = self.case.agent
        self.event = dict(self.case.scope, tripRevision=1, operationId="arrival", date="2026-12-27",
                          anchor="hotel", visited=["park"], spentFen=13000, arrival="2026-12-27T20:00+08:00")

    def restart(self):
        c = self.case
        c.agent = TripCommands.multiday(c.service, TripStore(c.path), "u", "t", c.data)
        c.scope.update(tripRevision=2)
        return c.propose()

    def test_resume(self):
        prior = self.agent.current()["trip"]["route"]["days"][0]
        r = self.agent.execute("finishDay", self.event)
        self.assertEqual(r, self.agent.execute("finishDay", self.event))
        proposal = self.restart()
        route = proposal["route"]
        self.assertEqual(route["days"][0], prior)
        self.assertEqual(route["spentFen"], 13000 + route["days"][1]["spentFen"])
        self.case.agent.execute("revisePlan", dict(self.case.scope, operationId="new", adopt=True,
            proposalId=proposal["proposalId"], confirmationId=proposal["confirmationId"]))
        self.assertEqual(len(self.agent.current()["trip"]["progress"]), 1)
        self.agent.execute("finishDay", dict(self.event, tripRevision=3, operationId="last", date="2026-12-28",
                          anchor="station", arrival="2026-12-28T17:00+08:00", visited=[], spentFen=3500))
        self.assertEqual(self.agent.current()["trip"]["status"], "finished")

    def test_missed_train(self):
        self.agent.execute("finishDay", dict(self.event, readyAt="2026-12-28T11:00+08:00"))
        self.assertEqual(self.restart()["route"]["status"], "blocked")

    def test_excess_and_bad_anchor(self):
        with self.assertRaises(ValueError):
            self.agent.execute("finishDay", dict(self.event, anchor="other"))
        self.agent.execute("finishDay", dict(self.event, spentFen=21000))
        self.assertEqual(self.restart()["route"]["rejected"], {"trip_budget": 1})


class Recall(unittest.TestCase):
    def setUp(self):
        self.row = dict(owner="u", scope="global", companionScope="solo", placeId="c", savedId="s",
                        kind="pose", active=True, allowRecall=True, sourceId="asset", action="PRIVATE",
                        historyTrip="old", episodeId="e", until="2027-01-01T00:00+08:00")
        self.row["from"] = "2026-12-20T00:00+08:00"
        self.history = Mock()
        self.history.get.return_value = dict(owner="u", status="available")
        self.history.snapshot.return_value = dict(episodes=[dict(episodeId="e", status="visited",
            place="北海公园", assetId="asset")])
        idx = RecallIndex("u", "t", lambda: [self.row], service=self.history)
        c = p1.Experience()
        c.setUp()
        self.s = OutingSession(c.session.discovery, c.session.state["intent"], c.session.provider, recall_index=idx)
        self.at = "2026-12-27T14:20+08:00"

    def test_match_and_revocation(self):
        view = self.s.current()
        self.assertEqual(view["suggestion"]["savedStops"], ["c"])
        self.assertNotIn("PRIVATE", str(view))
        self.assertEqual(self.s.at_stop("c", self.at)["action"], "PRIVATE")
        self.row["active"] = False
        self.assertIsNone(self.s.at_stop("c", self.at))
        self.assertEqual(self.s.current()["suggestion"]["savedStops"], [])

    def test_history_removal(self):
        self.history.get.return_value["status"] = "deleted"
        self.assertIsNone(self.s.at_stop("c", self.at))
        self.history.get.return_value["status"] = "available"
        self.history.snapshot.return_value = dict(episodes=[])
        self.assertIsNone(self.s.at_stop("c", self.at))

    def test_scope_and_dismiss(self):
        self.assertIsNone(self.s.at_stop("b", self.at))
        self.assertIsNone(self.s.at_stop("c", "2027-01-01T00:00+08:00"))
        self.s.at_stop("c", self.at, dismiss="s")
        self.assertIsNone(self.s.at_stop("c", self.at))

    @patch("routes.web_evidence.request", return_value="")
    def test_batch(self, fetch):
        cache = {}
        for row in SOURCES[-12:]:
            self.assertEqual(probe(row, cache)["status"], "unavailable")
        self.assertEqual(fetch.call_count, 2)

    def test_do_not_mix_directory_rows(self):
        row = SOURCES[-1]
        cache = {row["url"]: "<tr>郭沫若纪念馆</tr><tr>前海西街18号 全国重点文物保护单位</tr>"}
        self.assertEqual(probe(row, cache)["status"], "needs_review")
