import json
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from routes.check_beijing import locate


@patch("routes.check_beijing.HTTPSConnection")
class CheckBeijing(unittest.TestCase):
    def lookup(self, conn, rows):
        response = conn.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({"status": "1", "pois": rows}).encode()
        with redirect_stdout(StringIO()):
            return locate("烟袋斜街", "fixture")

    def test_street(self, conn):
        street = dict(name="烟袋斜街", adcode="110102", location="116.39,39.94", type="特色商业街")
        road = dict(street, type="道路名", location="116.38,39.94")
        self.assertEqual(self.lookup(conn, [road, street])["lon"], 116.39)
        self.assertIsNone(self.lookup(conn, [street, street]))
        self.assertIsNone(self.lookup(conn, [road]))

    def test_wrong_region(self, conn):
        row = dict(name="烟袋斜街", adcode="110102", location="116.39,39.94", type="特色商业街")
        for change in [dict(adcode="110101"), dict(location="120,30"), dict(name="烟袋斜街店")]:
            self.assertIsNone(self.lookup(conn, [dict(row, **change)]))
