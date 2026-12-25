import json
import unittest
from datetime import datetime, timedelta
from unittest.mock import Mock

from routes.outing_chat import OutingSession
from routes.outing_evidence import notes
from routes.outing_memory import AgentMemory, FileMemory
from routes.providers import instant
from routes.transit import BEIJING
from test_outing_chat import Snapshot


class ConnectedOuting(unittest.TestCase):
    def setUp(self):
        self.service = Mock(revision=1)
        self.binding = dict(owner="fixture", hypothesisId="h", revision=1, feature="less_walk")
        self.h = dict(hypothesisId="h", owner="fixture", revision=1, status="enabled",
                      scope="this_trip", tripId="trip", useScope="outing", companionScope="solo",
                      confirmed=True, evidenceIds=["e"], statement="private")
        self.service.get.return_value = self.h
        self.bridge = AgentMemory(self.service, "fixture", "trip", lambda: [self.binding])
        self.state = dict(items={"one": dict(place="中国钱币博物馆", kind="museum",
                                             district="西城区", address="西交民巷17号"),
                                 "two": dict(place="大千画廊美术馆", kind="gallery", district="西城区",
                                             address="南新华街11号(和平门地铁站D2西南口步行180米)")},
                          reserves={}, now=instant("2026-12-24T13:00+08:00"), rail=True)
        self.intent = dict(day="明天", start="两点", deadline="五点", museum="must", gallery="wish",
                           prefer="none", origin="起点", destination="终点")
        self.tip = dict(branchId="one", contributionId="c", publicTip="合成短评", status="visited",
                        active=True, moderated=True, allowQuote=True, allowModel=False,
                        observedOn=datetime.now(BEIJING).date().isoformat(), privateNote="secret")
        self.session = OutingSession(self.state, self.intent, Snapshot(), memory=self.bridge,
                                     contributions=lambda: [self.tip])

    def test_combined_and_undo(self):
        first = self.session.current()
        self.assertEqual(first["suggestion"]["decision"]["source"], "memory")
        result = self.session.edit("和朋友一起，少换乘，返程延后半小时", 0, "a")
        self.assertEqual(result["companions"], "friends")
        self.assertEqual(result["deadline"][11:16], "17:30")
        self.assertEqual(result["suggestion"]["decision"]["source"], "explicit")
        restored = self.session.edit("撤销", 1, "b")
        self.assertEqual(restored["suggestion"]["route"]["baseRevision"], 2)
        first["suggestion"]["route"]["baseRevision"] = 2
        self.assertEqual(restored["suggestion"], first["suggestion"])

    def test_partial_failures_do_not_modify(self):
        for text in ("少换乘，步行最多10米", "少换乘，跳过博物馆", "和朋友一起，公交免费",
                     "少走路，最快到达", "博物馆停留180分钟"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.session.edit(text, 0, "bad")
        self.assertEqual(self.session.current()["revision"], 0)
        self.assertFalse(self.session.history)

    def test_stay_absolute_deadline_and_drop(self):
        result = self.session.edit("博物馆停留60分钟，截止时间改到17:30", 0, "a")
        self.assertEqual(result["deadline"][11:16], "17:30")
        self.assertIn(60, [s["stay"] for s in result["suggestion"]["route"]["timeline"]])
        result = self.session.edit("不去美术馆了", 1, "b")
        self.assertEqual(result["suggestion"]["names"], ["起点", "中国钱币博物馆", "终点"])

    def test_current_and_undo_after_correction(self):
        self.session.edit("延后半小时", 0, "old")
        self.service.revision = 2
        self.h.update(status="disabled", revision=2, confirmed=False)
        changed = self.session.current()
        self.assertEqual(changed["revision"], 2)
        self.assertIsNone(changed["suggestion"]["decision"]["basis"])
        with self.assertRaisesRegex(ValueError, "REVISION_CONFLICT"):
            self.session.edit("延后半小时", 0, "old")
        self.assertIsNone(self.session.edit("撤销", 2, "back")["suggestion"]["decision"]["basis"])

    def test_tips_are_view_only(self):
        output = self.session.edit("延后半小时", 0, "later")
        self.assertIn("合成短评", str(output))
        self.assertNotIn("secret", str(output))
        self.assertNotIn("合成短评", str(self.session.receipts))
        self.assertNotIn("合成短评", str(self.session.history))
        self.tip.update(active=False)
        self.assertNotIn("合成短评", str(self.session.edit("延后半小时", 0, "later")))
        self.assertNotIn("合成短评", str(self.session.edit("撤销", 1, "undo")))

    def test_latest_tip_before_truncation(self):
        today = datetime.now(BEIJING).date()
        rows = [dict(self.tip, contributionId=str(i), publicTip=f"测试短评{i}",
                     observedOn=(today - timedelta(days=i)).isoformat()) for i in range(4, -1, -1)]
        self.session.contributions = lambda: rows
        tips = next(v["tips"] for v in self.session.current()["suggestion"]["visits"] if v["tips"])
        self.assertEqual(tips[0]["tip"], "测试短评0")
        self.assertEqual(rows[0]["contributionId"], "4")

    def test_expiry_precedes_memory_refresh(self):
        self.session.clock = lambda: self.session.created + 600
        self.service.get.reset_mock()
        with self.assertRaisesRegex(ValueError, "快照"):
            self.session.current()
        self.service.get.assert_not_called()

    def test_no_cross_branch_or_missing_moderation(self):
        for changes in (dict(branchId="other"), dict(moderated=False), dict(allowQuote=False),
                        dict(publicTip="联系13812345678"), dict(observedOn="2000-01-01")):
            self.session.contributions = lambda: [dict(self.tip, **changes)]
            self.assertNotIn("合成短评", str(self.session.current()))
            self.assertNotIn("13812345678", str(self.session.current()))

    def test_source_backed_activities(self):
        details = list(notes(self.session.current()["suggestion"]))
        self.assertIn("二层古代钱币", str(details))
        self.assertIn("用墨和留白", str(details))
        self.assertNotIn("private", str(self.bridge.read()))

    def test_file_snapshot_owner_and_revision(self):
        file = Mock()
        data = dict(owner="fixture", tripId="trip", revision=1, hypotheses=[self.h], bindings=[self.binding])
        file.read_text.return_value = json.dumps(data)
        reader = FileMemory(file, "fixture", "trip")
        self.assertEqual(reader.read(), self.bridge.read())
        with self.assertRaises(ValueError):
            FileMemory(file, "wrong", "trip").read()
        file.read_text.return_value = json.dumps(dict(data, hypotheses=[], revision=2))
        self.assertFalse(reader.read().bindings)

    def test_memory_change_cancels_pending_repair(self):
        with self.assertRaisesRegex(ValueError, "接受建议"):
            self.session.edit("步行最多100米", 0, "limit")
        self.service.revision = 2
        self.h.update(status="disabled", revision=2)
        self.session.current()
        with self.assertRaisesRegex(ValueError, "没有待确认"):
            self.session.edit("接受建议", 1, "accept")
        self.assertIsNone(self.session.current()["maxWalk"])

    def test_memory_change_during_plan(self):
        self.service.get.return_value = dict(self.h, owner="wrong")
        with self.assertRaisesRegex(ValueError, "MEMORY_SCOPE_MISMATCH"):
            self.session.current()
        self.assertEqual(self.session.revision, 0)
