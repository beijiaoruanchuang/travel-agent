import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from routes.agent_runtime import agent_type
from routes.beijing_outing import LocalWalk
from routes.outing_replay import demo_session, DemoTransport
from routes.route_agent import RouteAgent
from routes.trip_cli import TripCommands
from routes.trip_store import TripStore


class Lifecycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = agent_type()
        cls.Service = source.__enter__()
        cls.addClassCleanup(source.__exit__, None, None, None)

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = TripStore(Path(tmp.name) / "trip.db")
        self.session = demo_session()
        self.service = self.Service()
        self.cli = TripCommands(self.service, self.store, self.session, "u", "t")

    def save(self):
        self.cli.run("采纳行程")
        self.cli.run("确认采纳")

    def test_restart_progress_and_finish(self):
        self.save()
        self.session.edit("14:50离开第一站", 0, "a")
        self.assertEqual(self.store.read("u","t")["trip"]["order"], ["books","museum","station"])
        restarted = TripCommands.resume(self.service, self.store, "u", "t", DemoTransport())
        s = restarted.session
        self.assertEqual(s.current()["progress"][0]["delayMinutes"], 20)
        s.edit("15:30离开第一站", s.revision, "b")
        s.edit("16:00到达终点", s.revision, "c")
        trip = self.store.read("u","t")["trip"]
        self.assertEqual(trip["status"], "finished")
        self.assertEqual(len(trip["progress"]), 2)
        self.assertEqual(trip["arrival"][11:16], "16:00")

    def test_direct(self):
        self.session.edit("确认直接返程", 0, "direct")
        self.save()
        self.assertEqual(self.store.read("u", "t")["trip"]["order"], ["start", "station"])

    def test_unrelated_capture(self):
        self.save()
        self.service.execute("capture", dict(owner="u",operationId="note",baseRevision=0,
                                             sourceType="text",rawText="合成记录"))
        reopened = RouteAgent.reopen(self.service,self.store,"u","t",lambda: LocalWalk(DemoTransport()))
        result = reopened.execute("suggest",dict(owner="u",tripId="t",operationId="s",baseRevision=1,tripRevision=1))
        self.assertTrue(result["data"]["canAdopt"])

    def test_keep_optional_with_shorter_stay(self):
        out = self.session.edit("15:45离开第一站", 0, "leave")
        self.assertEqual(out["removedVisits"], ["乙博物馆"])
        self.assertEqual(out["keepStops"]["savedMinutes"], 5)
        self.assertEqual(out["keepStops"]["slack"], 0)
        verified = self.session.edit("接受建议", 1, "accept")
        self.assertEqual(verified["suggestion"]["route"]["timeline"][0]["stay"], 15)
        self.assertIn("乙博物馆",verified["suggestion"]["names"])

    def test_no_shorten_explicit_stay(self):
        self.session.edit("博物馆停留20分钟", 0, "fixed")
        out = self.session.edit("15:45离开第一站", 1, "leave")
        self.assertFalse(out["keepStops"])

    def test_map(self):
        from routes.amap import polylines
        from routes.route_view import map_view
        path = "116.4,39.9;116.5,39.8"
        paths = polylines([dict(polyline=dict(polyline=path)), dict(polyline="999,0;0,0")])
        self.assertEqual(paths,[path])
        stops = [dict(stopId=k, point=dict(crs="GCJ-02",lon=x,lat=39.9)) for k,x in (("a",116.4),("b",116.5))]
        route = dict(order=["a","b"],legs=[dict(mode="transit",polylines=paths)])
        leg = map_view(route, stops)["legs"][0]
        self.assertIn("mode=bus",leg["navigationUri"])
        self.assertEqual(leg["polylines"],[path])
        stops[0]["point"] = None
        self.assertIsNone(map_view(route, stops)["legs"][0]["navigationUri"])

    def test_host_gateway_and_impact(self):
        args=dict(owner="u",tripId="t",baseRevision=0,tripRevision=0)
        first=self.cli.execute("suggest",dict(args,operationId="s"))["data"]["proposal"]
        with self.assertRaisesRegex(ValueError,"LOCKED_STOP"):
            self.cli.execute("revisePlan",dict(args,operationId="bad",proposalId=first["proposalId"],
                changes=[dict(op="remove",candidateId="books")]))
        revised=self.cli.execute("revisePlan",dict(args,operationId="r",proposalId=first["proposalId"],
            changes=[dict(op="remove",candidateId="museum")]))
        impact=revised["data"]["delta"]
        self.assertEqual(impact["removed"],["乙博物馆"])
        self.assertEqual(impact["protected"],["甲书店"])
        self.assertEqual(impact["walkMeters"],-600)
        self.assertTrue(impact["feesIncomplete"])

    def test_progress_conflict_does_not_advance(self):
        self.save()
        other=TripCommands(self.service,self.store,demo_session(),"u","t")
        other.run("采纳行程")
        other.run("确认采纳")
        with self.assertRaisesRegex(ValueError,"TRIP_REVISION_CONFLICT"):
            self.session.edit("14:50离开第一站",0,"a")
        self.assertFalse(self.session.current()["progress"])
        self.assertEqual(self.store.read("u","t")["revision"],2)

    def test_revoke_used_memory_only(self):
        from unittest.mock import Mock
        from routes.outing_memory import AgentMemory
        link = dict(hypothesisId="h", revision=1, feature="less_walk", owner="u")
        row = dict(link, status="enabled", confirmed=True, useScope="outing", companionScope="solo",
                   scope="this_trip", tripId="t", evidenceIds=["e"])
        self.service.get = Mock(return_value=row)
        mem = AgentMemory(self.service, "u", "t", lambda: [link])
        self.session = demo_session(memory=mem)
        self.cli = TripCommands(self.service, self.store, self.session, "u", "t")
        self.save()
        def reopen():
            return RouteAgent.reopen(self.service, self.store, "u", "t", lambda: LocalWalk(DemoTransport()))
        self.assertEqual(reopen().plan["prefer"], "less_walk")
        self.cli.execute("capture",dict(owner="u",tripId="t",operationId="note",baseRevision=0,
                                        sourceType="text",rawText="无关记录"))
        self.assertEqual(reopen().plan["prefer"], "less_walk")
        row.update(status="disabled",revision=2)
        fresh = reopen()
        self.assertTrue(fresh.refresh_required)
        self.assertEqual(fresh.plan["prefer"], "fast")
        self.assertEqual(fresh.plan["dependencies"], [])

    def test_persist_blocked_and_no_undo_across_progress(self):
        self.session.edit("博物馆预约14:40-15:00",0,"reserve")
        self.save()
        out = self.session.edit("15:15离开第一站",1,"late")
        self.assertEqual(out["status"],"blocked")
        resumed = TripCommands.resume(self.service,self.store,"u","t",DemoTransport())
        self.assertEqual(resumed.session.current()["status"],"blocked")
        with self.assertRaisesRegex(ValueError,"UNDO_CONFLICT"):
            resumed.run("撤销采纳")
        resumed.session.edit("确认直接返程",0,"direct")
        resumed.run("采纳行程")
        resumed.run("确认采纳")
        resumed.run("撤销采纳")
        self.assertEqual(self.store.read("u","t")["trip"]["order"],["books","museum","station"])
