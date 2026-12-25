import unittest
from unittest.mock import patch

from routes.audit_beijing import audit
from routes.providers import instant
from test_outing_chat import Snapshot


class AuditTests(unittest.TestCase):
    start = instant("2026-12-25T14:00+08:00")

    @patch("routes.audit_beijing.nearby", return_value={"reason": "ambiguous"})
    def test_blocked_pairs_stay_in_denominator(self, nearby):
        reports = list(audit("test", self.start))
        self.assertEqual(sum(len(r["blocked"]) for r in reports), 6)
        self.assertEqual(nearby.call_count, 3)

    @patch("routes.audit_beijing.BeijingModes", return_value=Snapshot())
    @patch("routes.audit_beijing.nearby")
    def test_direct_only_does_not_count_as_visit(self, nearby, provider):
        nearby.return_value = dict(anchors={}, items={}, reserves={}, searchRows=0, searchErrors=[])
        rows = [row for pair in audit("test", self.start) for row in pair["cases"]]
        self.assertEqual([r["status"] for r in rows], ["no_candidate"] * 6)

    @patch("routes.audit_beijing.BeijingModes", return_value=Snapshot())
    @patch("routes.audit_beijing.nearby")
    def test_unknowns_and_slack(self, nearby, provider):
        nearby.return_value = dict(anchors={}, items={"park-a": dict(place="合成公园", kind="park", point={})},
                                   reserves={}, rail=True, searchRows=1, searchErrors=[])
        row = next(audit("test", self.start))["cases"][0]
        self.assertEqual(row["slack"], 100)
        self.assertEqual(row["status"], "unknown")
        self.assertEqual(row["unknowns"], ["fees", "opening"])
        self.assertFalse(row["reviewed"])
