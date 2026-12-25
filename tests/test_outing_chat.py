import unittest
from unittest.mock import Mock

from routes.outing_chat import OutingSession
from routes.providers import instant


class Snapshot:
    source = "fixture"

    def __init__(self):
        self.cache = {}
        self.errors = set()
        self.block = None

    def choices(self, a, b, at, *, walking_only):
        if self.block in (a, b):
            return []
        self.cache[a, b, at] = True
        def row(minutes, meters):
            return dict(mode="walk" if walking_only else "transit", minutes=minutes,
                        walkMeters=meters, meters=1200, lines=[], transfers=0,
                        feeFen=0, queriedAt=at.isoformat())
        return [row(10, 500)] if walking_only else [row(20, 700), row(30, 250)]


class Conversation(unittest.TestCase):
    def setUp(self):
        self.provider = Snapshot()
        self.clock = Mock(return_value=0)
        discovery = dict(items={"a": dict(place="公园甲", kind="park")},
                         reserves={"b": dict(place="公园乙", kind="park")},
                         now=instant("2026-12-24T13:00+08:00"), rail=True)
        intent = dict(day="明天", start="两点", deadline="五点", origin="起点", destination="终点",
                      park="must", cafe="avoid", prefer="none")
        self.session = OutingSession(discovery, intent, self.provider, clock=self.clock)

    def test_replay(self):
        first = self.session.current()
        swapped = self.session.edit("这个公园我去过了，换一个。", 0, "replace")
        self.assertEqual(swapped["suggestion"]["names"], ["起点", "公园乙", "终点"])
        easy = self.session.edit("今天有点累，不想走那么多路", 1, "walk")
        self.assertLess(easy["suggestion"]["walkMeters"], swapped["suggestion"]["walkMeters"])
        self.assertEqual(easy["change"], dict(walkMeters=-450, arrivalMinutes=10, slackMinutes=-10))
        later = self.session.edit("高铁改签了，多出来一个小时", 2, "delay")
        self.assertEqual(later["suggestion"]["route"]["slack"], easy["suggestion"]["route"]["slack"] + 60)
        self.assertEqual(later["queries"], swapped["queries"])
        undo = self.session.edit("算了，还是恢复刚才的路线", 3, "undo")
        self.assertEqual(undo["deadline"], easy["deadline"])
        self.assertEqual(undo["suggestion"]["names"], easy["suggestion"]["names"])
        self.assertEqual(undo["revision"], 4)
        self.session.edit("撤销", 4, "undo2")
        restored = self.session.edit("撤销", 5, "undo3")
        self.assertEqual(restored["suggestion"]["names"], first["suggestion"]["names"])

    def test_failed_alternative_preserves_version(self):
        self.provider.block = "b"
        with self.assertRaises(ValueError):
            self.session.edit("换个公园", 0, "swap")
        self.assertEqual(self.session.revision, 0)
        self.assertEqual(self.session.current()["suggestion"]["names"][1], "公园甲")

    def test_no_recycling(self):
        self.session.edit("换一个", 0, "swap")
        with self.assertRaisesRegex(ValueError, "同类候选"):
            self.session.edit("换一个", 1, "swap2")
        self.assertEqual(self.session.revision, 1)

    def test_receipts_are_isolated(self):
        result = self.session.edit("少走路", 0, "a")
        result["suggestion"]["names"].clear()
        self.session.edit("提前半小时", 1, "b")
        replay = self.session.edit("少走路", 0, "a")
        self.assertTrue(replay["suggestion"]["names"])
        self.assertEqual(self.session.revision, 2)
        with self.assertRaisesRegex(ValueError, "OPERATION_ID_REUSED"):
            self.session.edit("少换乘", 0, "a")
        with self.assertRaisesRegex(ValueError, "REVISION_CONFLICT"):
            self.session.edit("少换乘", 0, "c")

    def test_unsupported_and_expiry(self):
        for text in ("跳过公园", "换一个，再提前半小时", "少走路，不要坐公交", "撤销"):
            with self.assertRaises(ValueError):
                self.session.edit(text, 0, "bad")
        self.clock.return_value = 601
        with self.assertRaisesRegex(ValueError, "快照"):
            self.session.edit("少走路", 0, "expired")

    def test_too_early_preserves_plan(self):
        self.session.edit("提前半小时", 0, "first")
        with self.assertRaises(ValueError):
            self.session.edit("提前99分钟", 1, "time")
        self.assertEqual(self.session.revision, 1)
