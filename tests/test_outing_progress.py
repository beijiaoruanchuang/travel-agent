import unittest
from unittest.mock import Mock

from routes.outing_memory import AgentMemory
from routes.outing_replay import demo_session


class Progress(unittest.TestCase):
    def setUp(self):
        self.clock = Mock(return_value=0)
        self.s = demo_session(clock=self.clock)

    def edit(self, text):
        return self.s.edit(text, self.s.revision, str(self.s.revision))

    def test_late_with_booking_then_return(self):
        self.edit("博物馆预约14:40-15:00")
        self.clock.return_value = 3600
        cmd = "我已经逛完甲书店了，比预计晚了45分钟，现在有点累"
        out = self.edit(cmd)
        self.assertEqual(out["status"], "blocked")
        self.assertIsNone(out["suggestion"])
        self.assertIn("最晚入场 15:00", out["blocked"])
        self.assertEqual(out["progress"][0]["departure"][11:16], "15:15")
        self.assertEqual(out["direct"]["walkMeters"], 200)
        self.assertEqual(self.s.edit(cmd, 1, "1"), out)
        with self.assertRaisesRegex(ValueError, "确认直接返程"):
            self.edit("直接返程")
        result = self.edit("确认直接返程")
        self.assertEqual(result["suggestion"]["arrival"], out["direct"]["arrival"])
        self.assertEqual(result["suggestion"]["route"]["order"], ["books", "station"])
        self.assertEqual(self.edit("撤销")["status"], "blocked")
        self.edit("确认直接返程")
        rev = self.s.revision
        end = self.edit("15:45到达终点")
        self.assertEqual(end["status"], "finished")
        self.assertEqual(self.s.edit("15:45到达终点", rev, str(rev)), end)
        self.assertEqual(self.s.current(), end)
        with self.assertRaises(ValueError):
            self.edit("撤销")

    def test_no_repeat_prefix_or_old_receipt(self):
        self.edit("步行最多2000米")
        out = self.edit("14:40离开甲书店")
        self.assertEqual(out["maxWalk"], 1400)
        self.assertEqual(out["suggestion"]["route"]["order"], ["books", "museum", "station"])
        self.assertTrue(all(a != "start" for a, _, _ in self.s.provider.cache))
        with self.assertRaisesRegex(ValueError, "REVISION_CONFLICT"):
            self.s.edit("步行最多2000米", 0, "0")
        with self.assertRaises(ValueError):
            self.edit("撤销")
        done = self.edit("逛完乙博物馆，准时")
        self.assertEqual(done["maxWalk"], 800)
        self.assertEqual(len(done["progress"]), 2)
        self.assertEqual(done["suggestion"]["names"], ["乙博物馆", "返程车站"])
        self.assertEqual(done["suggestion"]["walkMeters"], 700)

    def test_invalid_events_do_not_move_cursor(self):
        for cmd in ("离开甲书店", "13:00离开第一站", "15:00离开乙博物馆",
                    "逛完第一站，晚了20分钟，取消预约", "12:00到达终点"):
            with self.subTest(cmd=cmd), self.assertRaises(ValueError):
                self.edit(cmd)
        self.assertEqual(self.s.current()["progress"], [])
        self.assertEqual(self.s.revision, 0)

    def test_missed_last_train_buffer(self):
        result = self.edit("16:40离开第一站")
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["direct"]["slack"], -30)
        self.assertEqual(self.edit("最晚18:30")["suggestion"]["names"][0], "甲书店")

    def test_optional_dropped_and_cache_refresh(self):
        result = self.edit("16:00离开第一站")
        self.assertEqual(result["removedVisits"], ["乙博物馆"])
        self.assertEqual(result["suggestion"]["route"]["slack"], 10)
        self.clock.return_value = 660
        with self.assertRaisesRegex(ValueError, "快照"):
            self.s.current()
        fresh = self.edit("重新规划")
        self.assertEqual(fresh["progress"], result["progress"])

    def test_progress_survives_outage_and_recovery(self):
        original = self.s.provider.choices
        self.s.provider.choices = Mock(return_value=[])
        out = self.edit("14:50离开第一站")
        self.assertIsNone(out["direct"])
        self.assertIsNone(out["suggestion"])
        self.s.provider.choices = original
        self.assertEqual(self.edit("重新规划")["suggestion"]["names"][0], "甲书店")

    def test_memory_revoked_before_departure(self):
        service = Mock(revision=1)
        link = dict(owner="u", hypothesisId="h", revision=1, feature="less_walk")
        service.get.return_value = dict(link, status="enabled", confirmed=True, scope="this_trip",
                                        tripId="t", useScope="outing", companionScope="solo", evidenceIds=["e"])
        self.s = demo_session(memory=AgentMemory(service, "u", "t", lambda: [link]))
        self.assertEqual(self.s.current()["suggestion"]["decision"]["source"], "memory")
        service.revision = 2
        service.get.return_value.update(status="disabled", revision=2)
        out = self.edit("14:45离开第一站")
        self.assertEqual(out["suggestion"]["decision"]["source"], "default")
        self.assertEqual(out["memoryRevision"], 2)
