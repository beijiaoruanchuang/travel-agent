import unittest
from copy import deepcopy
from datetime import timedelta
from unittest.mock import Mock, patch

from routes.mixed import compare_modes
from routes.providers import instant
from routes.transit import BeijingModes, parse_trip

AT = "2026-12-25T14:00+08:00"
POINT = dict(crs="GCJ-02", lon=116.4, lat=39.9)
LINE = dict(name="测试线", departure_stop=dict(name="甲"), arrival_stop=dict(name="乙"))
TRIP = dict(distance="2000", walking_distance="300", cost=dict(duration="601", transit_fee="3.50"),
            segments=[dict(bus=dict(buslines=[LINE])), dict(walking=dict(distance="150")),
                      dict(bus=dict(buslines=[LINE]))])


def walk(minutes=15):
    return dict(mode="walk", minutes=minutes, meters=900, walkMeters=900,
                feeFen=0, transfers=0, lines=[], queriedAt=AT)


def transit(minutes=20):
    return dict(parse_trip(TRIP), minutes=minutes, queriedAt=AT)


class TransitTests(unittest.TestCase):
    def test_cost_and_transfer(self):
        trip = parse_trip(TRIP)
        self.assertEqual((trip["minutes"], trip["feeFen"], trip["transfers"]), (11, 350, 1))
        for fee in ("", "NaN", "3.456", None, -1):
            cost = dict(TRIP["cost"], transit_fee=fee)
            self.assertIsNone(parse_trip(dict(TRIP, cost=cost))["feeFen"])
        with self.assertRaises(ValueError):
            parse_trip(dict(TRIP, segments=[dict(bus=dict(buslines=[LINE, LINE]))]))

    @patch("routes.transit.time.sleep")
    @patch("routes.transit._request")
    def test_cache_by_minute_and_limit(self, request, sleep):
        request.return_value = dict(status="1", route=dict(transits=[{}, TRIP]))
        provider = BeijingModes(dict(a=POINT, b=POINT), "fixture", limit=3)
        provider.walk.query = Mock(return_value=walk())
        at = instant("2026-12-24T16:05+00:00")
        for offset in (0, 0, 1, 2):
            options = provider.choices("a", "b", at + timedelta(minutes=offset))
            self.assertEqual(len(options), 1 if offset == 2 else 2)
        self.assertEqual(request.call_count, 2)
        provider.walk.query.assert_called_once()
        args = request.call_args.args[0]
        self.assertEqual((args["date"], args["time"]), ("2026-12-25", "00:06"))
        self.assertIn("query_limit", provider.errors)

    @patch("routes.transit.time.sleep")
    @patch("routes.transit._request", side_effect=TimeoutError)
    def test_fallback(self, request, sleep):
        provider = BeijingModes(dict(a=POINT, b=POINT), "fixture")
        provider.walk.query = Mock(return_value=walk())
        self.assertEqual(provider.choices("a", "b", instant(AT)), [walk()])
        self.assertIn("transit_network_error", provider.errors)
        self.assertFalse(provider.choices("a", "missing", instant(AT)))
        request.assert_called_once()


class MixedTests(unittest.TestCase):
    def setUp(self):
        self.plan = dict(version=1, tripId="fixture", baseRevision=1, departure=AT,
                         deadline="2026-12-25T15:00+08:00", buffer=10, mode="mixed",
                         completed=[], origin="manual", order=list("ABC"), budgetFen=None,
                         stops=[dict(stopId=k, openingKnown=True, feeFen=0, locked=True,
                                     queue=0, stay=10 if k == "B" else 0) for k in "ABC"])
        self.provider = Mock(source="fixture")
        self.provider.choices.return_value = [walk(), transit()]

    def test_tradeoff_and_departures(self):
        original = deepcopy(self.plan)
        fast = compare_modes(self.plan, self.provider)
        self.assertEqual(fast["suggestion"]["walkMeters"], 1800)
        self.assertEqual([call.args[-1].minute for call in self.provider.choices.call_args_list],
                         [0, 25, 30])
        easy = compare_modes(self.plan, self.provider, prefer="less_walk")
        self.assertEqual(easy["suggestion"]["fareFen"], 700)
        self.assertEqual(easy["suggestion"]["route"]["slack"], 0)
        self.assertEqual(easy["suggestion"]["walkMeters"], 600)
        self.assertEqual(self.plan, original)

    def test_budget_and_physical_caps(self):
        self.plan["budgetFen"] = 350
        pick = compare_modes(self.plan, self.provider, max_walk=1200, max_transfers=1)["suggestion"]
        self.assertEqual((pick["transfers"], pick["fareFen"]), (1, 350))
        self.assertIsNone(compare_modes(self.plan, self.provider, max_walk=600)["suggestion"])
        self.provider.choices.return_value = [dict(transit(), feeFen=None)]
        result = compare_modes(self.plan, self.provider)
        self.assertEqual(result["rejected"]["unverified_budget"], 1)
        self.plan["budgetFen"] = None
        result = compare_modes(self.plan, self.provider)
        self.assertIsNone(result["suggestion"]["fareFen"])
        self.assertEqual(result["suggestion"]["route"]["status"], "unknown")

    def test_keep_cheapest_prefix(self):
        self.plan["budgetFen"] = 350
        self.provider.choices.side_effect = [[dict(transit(5), walkMeters=400), transit(10), walk()],
                                             [transit()], [transit()], [transit()]]
        result = compare_modes(self.plan, self.provider)
        self.assertEqual(result["suggestion"]["route"]["legs"][0]["mode"], "walk")

    def test_queue_and_closing(self):
        self.plan["stops"][1].update(queue=6, closesAt="2026-12-25T14:30+08:00")
        result = compare_modes(self.plan, self.provider)
        self.assertIsNone(result["suggestion"])
        self.assertEqual(result["rejected"]["closing"], 2)

    def test_unreachable_leg_cannot_pass_as_zero_minutes(self):
        self.provider.choices.return_value = [dict(walk(), reason="no_route")]
        result = compare_modes(self.plan, self.provider)
        self.assertEqual(result["rejected"]["missing_leg"], 1)
        self.assertIsNone(result["suggestion"])

    def test_no_request_on_denied_or_missing_intent(self):
        self.plan["requiredIntentIds"] = ["required"]
        self.assertEqual(compare_modes(self.plan, self.provider)["reason"], "required_intent")
        self.plan["origin"] = "denied"
        self.assertEqual(compare_modes(self.plan, self.provider)["reason"], "location_denied")
        self.provider.choices.assert_not_called()
