import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from routes.place_search import discover, SearchError


@patch("routes.place_search.HTTPSConnection")
class PlaceSearch(unittest.TestCase):
    def respond(self, conn, data):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(data).encode()

    def test_paging_and_projection(self, conn):
        p = dict(id="a", name="同名", business=dict(cost="45", rating="4.2",
                                                 opentime_today="10:00-17:00"))
        self.respond(conn, dict(status="1", pois=[p, p, dict(id="b", name="同名", business=[])]))
        result = discover("北京市", "书店", "fixture", page=2, size=25)
        query = parse_qs(urlsplit(conn.return_value.request.call_args.args[1]).query)
        self.assertEqual(query["page_num"], ["2"])
        self.assertEqual(query["city_limit"], ["true"])
        self.assertEqual(query["show_fields"], ["business"])
        self.assertEqual(len(result["items"]), 2)
        self.assertEqual(result["items"][0]["perPersonYuan"], "45")
        self.assertIsNone(result["items"][1]["perPersonYuan"])
        self.assertNotIn("fixture", json.dumps(result))
        self.assertNotIn("feeFen", result["items"][0])

    def test_preflight(self, conn):
        for options in [dict(size=26), dict(page=True), dict(page=0)]:
            with self.assertRaises(ValueError):
                discover("北京", "书店", "fixture", **options)
        conn.assert_not_called()

    def test_empty_vs_error(self, conn):
        self.respond(conn, dict(status="1", pois=[]))
        self.assertEqual(discover("北京", "书店", "fixture")["items"], [])
        self.respond(conn, dict(status="0", infocode="10021"))
        with self.assertRaisesRegex(SearchError, "10021"):
            discover("北京", "书店", "fixture")
        self.respond(conn, dict(status="1", pois=[{}]))
        with self.assertRaisesRegex(SearchError, "invalid_response"):
            discover("北京", "书店", "fixture")

    def test_timeout(self, conn):
        conn.return_value.request.side_effect = TimeoutError("fixture")
        with self.assertRaisesRegex(SearchError, "^timeout$"):
            discover("北京", "书店", "fixture")
