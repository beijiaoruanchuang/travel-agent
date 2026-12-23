import json
import unittest
from datetime import date
from unittest.mock import Mock, patch

from routes.check_opinions import example
from routes.opinions import contributed, interpret, public_tips, qianfan
from routes.source_review import review_route
from routes.web_evidence import SearchFailure


class Opinions(unittest.TestCase):
    def setUp(self):
        self.today = date(2026, 12, 23)
        self.rows = example(self.today)
        self.docs = contributed(self.rows, "fixture", self.today)
        self.claim = dict(id=0, quote=self.docs[0]["text"], topic="quiet",
                          when="周二上午", stance="positive")

    def test_opposing_observations(self):
        other = dict(self.claim, id=1, quote=self.docs[1]["text"], when="周末下午", stance="negative")
        model = Mock(return_value=dict(claims=[self.claim, other]))
        review = interpret("合成体验店", self.docs, model)
        self.assertEqual(review["mixedTopics"], ["quiet"])
        self.assertEqual([x["when"] for x in review["observations"]], ["周二上午", "周末下午"])
        self.assertEqual(review["status"], "review_required")

    def test_hallucinations(self):
        changes = [dict(id=True), dict(id=99), dict(quote="不存在的文字"), dict(when="昨天"),
                   dict(topic=["queue"]), dict(stance="approved")]
        model = Mock(return_value=dict(claims=[dict(self.claim, **c) for c in changes]))
        result = interpret("合成体验店", self.docs, model)
        self.assertEqual(result["rejected"], 6)
        self.assertEqual(result["observations"], [])

    def test_dropped_negation(self):
        self.docs[0]["text"] = "没有安静的座位"
        claim = dict(self.claim, quote="安静的座位", when="")
        result = interpret("合成体验店", self.docs, Mock(return_value={"claims": [claim]}))
        self.assertFalse(result["observations"])

    def test_consent_and_retraction(self):
        row = self.rows[0]
        for diff in [dict(status="planned"), dict(branchId="elsewhere"), dict(moderated=False),
                     dict(active=False), dict(allowModel=1), dict(allowQuote=False),
                     dict(observedOn="2020-01-01")]:
            self.assertFalse(contributed([dict(row, **diff)], "fixture", self.today))
        self.assertFalse(contributed([row, dict(row, active=False)], "fixture", self.today))
        model = Mock()
        interpret("合成体验店", [], model)
        model.assert_not_called()

    @patch("routes.opinions.request")
    def test_request_projection(self, request):
        request.return_value = json.dumps({"choices": [{"message": {"content": '{"claims":[]}'}}]})
        self.rows[0].update(privateNote="secret", publicTip="联系13812345678")
        docs = contributed(self.rows, "fixture", self.today)
        interpret("合成体验店", docs, lambda p, d: qianfan("key", "test", p, d))
        body = str(json.loads(request.call_args.args[2]))
        for value in ("secret", "13812345678", "contributionId", "branchId"):
            self.assertNotIn(value, body)

    @patch("routes.source_review.search_references")
    def test_public_snippet_not_displayed_as_quote(self, search):
        row = dict(title="合成体验店", snippet=self.docs[0]["text"], date="2026-12-20",
                   url="https://example.invalid/a")
        search.return_value = {"refs": [row]}
        trip = dict(suggestion=dict(sourceIds=["a"], visits=[dict(place="合成体验店")]))
        model = Mock(return_value=dict(claims=[self.claim]))
        result = review_route(trip, "北京", "test", self.today, model=model)
        item = result["stops"][0]["interpretation"]["observations"][0]
        self.assertNotIn("quote", item)
        self.assertEqual(item["kind"], "search_snippet")
        self.assertEqual(item["identity"], "name_only")
        self.assertEqual(result["modelRequests"], 1)

    def test_errors(self):
        for model in [Mock(side_effect=SearchFailure("http_401")), Mock(return_value={"claims": "bad"})]:
            result = interpret("店", self.docs, model)
            self.assertEqual(result["status"], "unavailable")
            self.assertFalse(result["observations"])

    def test_quote_permission_independent_of_model(self):
        row = dict(self.rows[0], allowModel=False, privateNote="private")
        self.assertFalse(contributed([row], "fixture", self.today))
        tips = public_tips([row], "fixture", self.today)
        self.assertEqual(tips[0]["tip"], row["publicTip"])
        self.assertNotIn("private", str(tips))
        row["active"] = False
        self.assertEqual(public_tips([row], "fixture", self.today), [])
