import unittest
from unittest.mock import patch

from routes.outing_intent import Clarify, extract, timing
from routes.providers import instant
from routes.web_evidence import SearchFailure

REQUEST = "明天下午两点从万宁桥出发，在什刹海一定要去书店，不去咖啡馆，四点前到北京南站，尽量少走路"
VALID = dict(day="明天", start="两点", deadline="四点", bookstore="must",
             cafe="avoid", prefer="less_walk", unsupported=False)


@patch("routes.outing_intent.silicon_json", return_value=VALID)
class IntentTests(unittest.TestCase):
    def test_projection_and_time(self, llm):
        intent = extract(REQUEST, "fixture")
        self.assertEqual(llm.call_args.args[-1], {"request": REQUEST})
        start, deadline = timing(intent, instant("2026-12-31T16:30+08:00"))
        self.assertEqual(start, instant("2027-01-01T14:00+08:00"))
        self.assertEqual(deadline.hour, 16)

    def test_mismatch(self, llm):
        for change in (dict(cafe="wish"), dict(bookstore="none"), dict(bookstore="wish"),
                       dict(day="今天"), dict(start=""), dict(prefer="fast"), dict(deadline="五点"),
                       dict(unsupported=True), dict(unsupported=0), dict(extra=True),
                       dict(start="四点", deadline="两点")):
            llm.return_value = dict(VALID, **change)
            with self.subTest(change=change), self.assertRaises(Clarify):
                extract(REQUEST, "fixture")

    def test_no_model_for_bad_scope_or_contacts(self, llm):
        for suffix in ("，预算30元", "，不坐地铁", "，联系13812345678", "，晚上七点", "，后天也行"):
            with self.assertRaises(Clarify):
                extract(REQUEST + suffix, "fixture")
        llm.assert_not_called()

    def test_timeout_and_invalid_json(self, llm):
        for failure in (SearchFailure("timeout"), ValueError("json")):
            llm.side_effect = failure
            with self.assertRaises(Clarify) as caught:
                extract(REQUEST, "fixture")
            self.assertEqual(caught.exception.code, "unavailable")

    def test_minutes_and_past(self, llm):
        llm.return_value = dict(VALID, day="今天", start="14:10", deadline="16:30")
        intent = extract(REQUEST.replace("明天", "今天").replace("两点", "14:10").replace("四点", "16:30"),
                         "fixture")
        start, deadline = timing(intent, instant("2026-12-25T13:30+08:00"))
        self.assertEqual((start.minute, deadline.minute), (10, 30))
        with self.assertRaises(Clarify):
            timing(intent, instant("2026-12-25T14:20+08:00"))
