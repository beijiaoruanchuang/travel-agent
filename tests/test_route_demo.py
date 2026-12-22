import json
import unittest
from pathlib import Path

from routes.demo import replay
from test_providers import sample


class Replay(unittest.TestCase):
    def test_golden(self):
        expected = Path(__file__).resolve().parents[1] / "test-fixtures/route-delay.expected.json"
        result = replay(sample())
        self.assertEqual(result, json.loads(expected.read_text(encoding="utf-8")))
        self.assertEqual(result["restored"]["slack"], -30)
        self.assertEqual(result["restored"]["timeline"][0]["queue"], 40)
