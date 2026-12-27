import json
import unittest
from datetime import date
from unittest.mock import patch

from routes.city_walk import generate, shortlist
from routes.experience_graph import ExperienceGraph, GRAPH
from routes.web_evidence import probe, search_public, SOURCES
from test_city_walk import Legs


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 12, 23)
        self.branch = dict(place="同名店", district="西城区", address="街1号", kind="bookstore")
        self.edge = dict(self.branch, feature="window_light", activity="拍窗光",
                         state="reviewed", reviewed="2026-12-01", expires="2026-12-24",
                         url="https://example.invalid/test")

    def test_exact_branch(self):
        graph = ExperienceGraph([self.edge])
        self.assertTrue(graph.lookup(self.branch, self.day)["evidence"])
        for changes in [dict(district="东城区"), dict(address="街11号"), dict(address=None)]:
            self.assertFalse(graph.lookup(dict(self.branch, **changes), self.day)["evidence"])

    def test_conflict_wins(self):
        graph = ExperienceGraph([dict(self.edge, state="conflict"), self.edge])
        self.assertFalse(graph.lookup(self.branch, self.day)["evidence"])

    def test_historical_not_current(self):
        item = dict(place="鲁迅书店", district="西城区", address="宫门口二条19号")
        self.assertFalse(GRAPH.lookup(item, self.day)["evidence"])

    def test_conflict_before_routing(self):
        row = dict(name="北京荷田书苑", address="鼓楼西大街大石碑胡同15号", adname="西城区",
                   type="书店", id="fixture", location="116.39,39.94")
        anchors = dict(start=dict(lon=116.39, lat=39.94), end=dict(lon=116.40, lat=39.94))
        holds = []
        items = shortlist([row, dict(row, id="other", address="其他路2号")], anchors,
                          {"bookstore": {"书店"}}, holds=holds)
        self.assertEqual(list(items), ["poi-other"])
        self.assertEqual(holds[0]["reason"], "category_review")

    def test_correction_undo_expiry(self):
        ref = dict(owner="demo", hypothesisId="h", revision=1)
        h = dict(ref, scope="this_trip", tripId="trip", useScope="walk", companionScope="solo",
                 confirmed=True, status="enabled", evidenceIds=["fixture"])
        binding = dict(ref, feature="window_light", label="窗光")
        graph = ExperienceGraph([self.edge])
        items = {"a": dict(self.branch, address="街2号"), "b": self.branch}

        def preview(memory, day="23"):
            when = "2026-12-" + day
            ctx = dict(owner="demo", tripId="trip", at=when + "T12:00+08:00",
                       use="walk", companions="solo", goals=["bookstore"], wishIds=[])
            return generate(Legs(), items, ctx, memory, [binding], deadline=when + "T12:50+08:00",
                            stay=10, buffer=5, graph=graph)["suggestion"]

        self.assertEqual(preview([])["sourceIds"], ["a"])
        result = preview([h])
        self.assertEqual(result["sourceIds"], ["b"])
        self.assertEqual(result["visits"][0]["evidence"][0]["url"], self.edge["url"])
        self.assertEqual(preview([dict(h, status="disabled")])["sourceIds"], ["a"])
        self.assertEqual(preview([h], "24")["sourceIds"], ["a"])

    @patch("routes.web_evidence.request")
    def test_untrusted_snippets(self, request):
        request.return_value = json.dumps({"references": [
            {"url": "https://example.invalid/a", "snippet": "同名店没有落地窗"},
            {"url": "file:///path", "snippet": "同名店有落地窗"}]})
        result = search_public("北京", "同名店", "fixture")
        self.assertEqual(result["status"], "review_required")
        self.assertEqual(len(result["leads"]), 1)
        self.assertNotIn("fixture", json.dumps(result))
        self.assertNotIn("fixture", request.call_args.args[2].decode())

    @patch("routes.web_evidence.request")
    def test_degrade(self, request):
        self.assertEqual(search_public("北京", "书店", None)["status"], "missing_key")
        request.assert_not_called()
        request.return_value = "invalid"
        self.assertEqual(search_public("北京", "书店", "fixture")["status"], "unavailable")
        self.assertEqual(probe(SOURCES[0])["status"], "needs_review")
        request.return_value = None
        self.assertEqual(probe(SOURCES[0])["status"], "unavailable")

    @patch("routes.web_evidence.request")
    def test_search_statuses(self, request):
        for refs, status in [([], "empty"), ([{"title": "无关结果"}], "no_match")]:
            request.return_value = json.dumps({"references": refs})
            result = search_public("北京", "同名店", "fixture")
            self.assertEqual(result["status"], status)
            self.assertEqual(result["referenceCount"], len(refs))
        request.return_value = json.dumps({"error_code": 401, "error_msg": "fixture"})
        result = search_public("北京", "同名店", "fixture")
        self.assertEqual(result["reason"], "401")
        self.assertNotIn("fixture", json.dumps(result))

    @patch("routes.web_evidence.HTTPSConnection")
    def test_http_failure_redacted(self, conn):
        conn.return_value.getresponse.return_value.status = 403
        result = search_public("北京", "同名店", "fixture")
        self.assertEqual(result, {"status": "unavailable", "reason": "http_403", "leads": []})

    @patch("routes.web_evidence.request")
    def test_title_and_snippet_are_only_leads(self, request):
        request.return_value = json.dumps({"references": [
            {"title": "广福观", "snippet": "山门与文化展", "url": "https://example.invalid/a"},
            {"title": "其他地点", "snippet": "展览", "url": "https://example.invalid/b"}]})
        result = search_public("北京市", "广福观", "fixture")
        self.assertEqual(result["status"], "review_required")
        self.assertEqual(result["referenceCount"], 2)
        self.assertEqual(len(result["leads"]), 1)
        self.assertEqual(result["leads"][0]["features"], ["architecture", "exhibition"])
