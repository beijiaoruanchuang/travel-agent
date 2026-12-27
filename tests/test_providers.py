import json
import unittest
from pathlib import Path
from unittest.mock import Mock

from routes.providers import FixtureProvider, instant, lookup


def sample():
    return json.loads((Path(__file__).resolve().parents[1] /
                       "test-fixtures/route-delay.json").read_text(encoding="utf-8"))


class Providers(unittest.TestCase):
    def test_direction_mode_and_source(self):
        data = sample()
        provider = FixtureProvider(data)
        dt = instant(data["plan"]["departure"])
        leg = lookup(provider, "B", "C", "walk", dt, "manual")
        self.assertEqual((leg["minutes"], leg["meters"], leg["source"]), (15, 900, "fixture"))
        for a, b, mode in [("C", "B", "walk"), ("B", "C", "drive")]:
            self.assertEqual(lookup(provider, a, b, mode, dt, "manual")["reason"], "missing_leg")

    def test_denied_timeout(self):
        provider = Mock(source="test")
        dt = instant(sample()["plan"]["departure"])
        args = provider, "B", "C", "walk", dt
        self.assertEqual(lookup(*args, "denied")["reason"], "location_denied")
        provider.query.assert_not_called()
        provider.query.side_effect = TimeoutError
        self.assertEqual(lookup(*args, "manual")["reason"], "timeout")
        provider.query.assert_called_once_with("B", "C", "walk", dt)
