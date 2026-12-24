import json
import unittest
from datetime import date
from unittest.mock import Mock, patch

from routes.source_review import review_route, screen
from routes.web_evidence import search_references


class RecentEvidence(unittest.TestCase):
    today = date(2026, 12, 24)
    visit = dict(place="书房(北街店)", address="北街10号楼")
    row = dict(title="书房(北街店)", snippet="周二上午很安静。", date="2026-12-20",
               url="https://example.invalid/review")

    def trip(self, count=1):
        return dict(suggestion=dict(sourceIds=list(range(count)), visits=[self.visit] * count))

    @patch("routes.web_evidence.request", return_value='{"references":[]}')
    def test_filter_scope(self, request):
        for recent in (True, False):
            search_references("北京", "店", "fixture", experience=True, recent=recent)
            payload = json.loads(request.call_args.args[2])
            self.assertEqual(payload.get("search_recency_filter"), "month" if recent else None)

    @patch("routes.web_evidence.request", return_value='{"code":123,"message":"private"}')
    def test_error_projection(self, request):
        result = search_references("北京", "店", "fixture", experience=True)
        self.assertEqual(result["reason"], "123")
        self.assertNotIn("private", str(result))

    def test_recent_lead_survives_cutoff(self):
        old = [dict(self.row, url=f"https://example.invalid/{i}", date="2020-01-01",
                    snippet="北街10号楼正在排队") for i in range(4)]
        result = screen(old + [self.row], self.visit, self.today)
        self.assertEqual(result["recentHttpsMatches"], 1)
        self.assertEqual(result["leads"][0]["url"], self.row["url"])

    def test_other_store_in_snippet(self):
        row = dict(self.row, snippet="书房（南街店）北街10号楼要预约")
        self.assertEqual(screen([row], self.visit, self.today)["uniqueMatches"], 0)

    @patch("routes.source_review.search_references")
    def test_no_inference_for_undated_or_old(self, search):
        model = Mock()
        for day in (None, "2020-01-01", "2027-01-01"):
            search.return_value = dict(refs=[dict(self.row, date=day)])
            result = review_route(self.trip(), "北京", "fixture", self.today, model=model)
            self.assertEqual(result["modelRequests"], 0)
        model.assert_not_called()

    @patch("routes.source_review.search_references")
    def test_screen_only_and_limit(self, search):
        search.return_value = dict(refs=[self.row])
        result = review_route(self.trip(), "北京", "fixture", self.today, experience=True)
        search.assert_called_once_with("北京", self.visit["place"], "fixture", experience=True)
        self.assertNotIn("interpretation", result["stops"][0])
        model = Mock(return_value={"claims": []})
        result = review_route(self.trip(3), "北京", "fixture", self.today, model=model)
        self.assertEqual(model.call_count, 2)
        self.assertEqual(result["stops"][2]["interpretation"]["status"], "budget_exhausted")
