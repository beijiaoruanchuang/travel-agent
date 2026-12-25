import unittest
from unittest.mock import patch

from routes.amap import AmapWalking
from routes.providers import instant, lookup


@patch("routes.amap._request")
class Walking(unittest.TestCase):
    def setUp(self):
        self.points = {"a": {"crs": "GCJ-02", "lon": 120.1234567, "lat": 30},
                       "b": {"crs": "GCJ-02", "lon": 120.13, "lat": 30.01}}

    def leg(self, key="test", mode="walk"):
        return lookup(AmapWalking(self.points, key), "a", "b", mode,
                      instant("2026-12-19T16:00+08:00"), "manual")

    def test_success(self, request):
        request.return_value = {"status": "1", "route": {"paths": [
            {"distance": "101", "cost": {"duration": "61"}}]}}
        leg = self.leg()
        self.assertEqual((leg["minutes"], leg["meters"]), (2, 101))
        params = request.call_args.args[0]
        self.assertEqual(params["origin"], "120.123457,30.000000")
        self.assertEqual(params["show_fields"], "cost")
        self.assertNotIn("key", leg)

    def test_preflight(self, request):
        self.assertEqual(self.leg(None)["reason"], "missing_key")
        self.assertEqual(self.leg(mode="drive")["reason"], "unsupported_mode")
        self.points["a"]["crs"] = "WGS84"
        self.assertEqual(self.leg()["reason"], "missing_gcj02")
        request.assert_not_called()

    def test_bad_data(self, request):
        for data, reason in [({"status": "0"}, "provider_error"),
                             ({"status": "1", "route": {"paths": []}}, "no_route"),
                             ({"status": "1", "route": {"paths": [{"distance": "10"}]}},
                              "invalid_response")]:
            request.return_value = data
            self.assertEqual(self.leg()["reason"], reason)

    def test_transport(self, request):
        for error, reason in [(TimeoutError(), "timeout"), (OSError(), "network_error")]:
            request.side_effect = error
            self.assertEqual(self.leg()["reason"], reason)
