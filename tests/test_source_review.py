import unittest
from copy import deepcopy
from datetime import date
from unittest.mock import patch

from routes.source_review import review_route, screen


class WebReview(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 12, 23)
        self.visit = dict(place="书房(北街店)", address="北街10号楼", privateNote="private")
        self.row = dict(title="书房（北街店）", snippet="北街10号楼，需预约", date="2026-12-20",
                        url="https://test.gov.cn/article?id=1")
        self.route = {"suggestion": dict(sourceIds=["A", "B"],
                                         visits=[self.visit, dict(self.visit, address="北街11号楼")])}

    def test_deduplication(self):
        other = dict(self.row, url=self.row["url"] + "&utm_source=foo#part")
        result = screen([self.row, other], self.visit, self.day)
        self.assertEqual(result["uniqueMatches"], 1)
        self.assertEqual(result["duplicateCount"], 1)
        self.assertEqual(result["reviewAlerts"], ["reservation"])

    def test_reprint(self):
        row = dict(self.row, snippet="北街10号楼" + "暂停营业" * 10)
        result = screen([row, dict(row, url="https://example.invalid/b")], self.visit, self.day)
        self.assertEqual(result["uniqueMatches"], 1)

    def test_name_variants(self):
        for title in ("书房北街店", "北街店·书房", "书房（北街店）"):
            self.assertEqual(screen([dict(self.row, title=title)], self.visit, self.day)["uniqueMatches"], 1)
        for title in ("书房", "书房南街店", "书房(南街店)和北街店"):
            self.assertEqual(screen([dict(self.row, title=title)], self.visit, self.day)["uniqueMatches"], 0)

    def test_dates(self):
        for value in ("2023-01-01", "2027-01-01", None):
            result = screen([dict(self.row, date=value)], self.visit, self.day)
            self.assertFalse(result["reviewAlerts"])

    def test_link_policy(self):
        rows = [dict(self.row, url=x) for x in ["file:///x", "https://x.invalid@other.com/a",
                                                "http://test.invalid/x"]]
        result = screen(rows, self.visit, self.day)
        self.assertEqual(result["invalidCount"], 2)
        self.assertIsNone(result["leads"][0]["url"])
        self.assertFalse(result["reviewAlerts"])

    @patch("routes.source_review.search_references")
    def test_private_isolation(self, search):
        original = deepcopy(self.route)
        search.return_value = {"refs": [self.row]}
        result = review_route(self.route, "北京", "fixture", self.day)
        search.assert_called_once_with("北京", "书房(北街店)", "fixture")
        self.assertEqual(self.route, original)
        self.assertNotIn("private", str(result))
        self.assertEqual(result["stops"][0]["reviewAlerts"], ["reservation"])
        self.assertFalse(result["stops"][1]["reviewAlerts"])

    @patch("routes.source_review.search_references")
    def test_budget_and_errors(self, search):
        search.return_value = {"status": "unavailable", "leads": []}
        self.assertEqual(review_route(self.route, "北京", None, self.day)["requests"], 0)
        self.assertEqual(review_route({}, "北京", "fixture", self.day)["requests"], 0)
        pick = self.route["suggestion"]
        pick.update(sourceIds=["A", "B", "C"], visits=[dict(place=k) for k in "ABC"])
        result = review_route(self.route, "北京", "fixture", self.day)
        self.assertEqual(search.call_count, 2)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["stops"][-1]["status"], "budget_exhausted")

    @patch("routes.city_walk.time.sleep")
    @patch("routes.city_walk.locate")
    @patch("routes.city_walk.search_page")
    @patch("routes.city_walk.AmapWalking")
    def test_quick_tomorrow(self, walking, search, locate, sleep):
        from routes.city_walk import demo
        from test_city_walk import Legs
        walking.return_value = Legs()
        locate.return_value = dict(lon=116.39, lat=39.94)
        search.return_value = [dict(id=str(i), name="店" + str(i), location="116.39,39.94",
                                    type=kind, business=dict(opentime_today="05:00-07:00"))
                               for i, kind in enumerate(["书店", "书店", "咖啡厅", "咖啡厅"])]
        result = demo("fixture", quick=True, tomorrow=True)
        self.assertEqual(result["walkingQueries"], 7)
        self.assertEqual(result["shortlisted"], 2)
        self.assertEqual(len(result["trials"]), 4)
        self.assertTrue(all(v["hours"] is None for v in result["suggestion"]["visits"]))
