import unittest
from unittest.mock import Mock, patch

from routes.beijing_places import resolve
from routes.outing_chat import OutingSession
from routes.providers import instant
from routes.transit import BeijingModes
from test_outing_chat import Snapshot


POINT = dict(crs="GCJ-02", lon=116.4, lat=39.9)


class Detours(unittest.TestCase):
    def setUp(self):
        self.provider = Snapshot()
        self.provider.add_point = Mock()
        self.locate = Mock(side_effect=lambda name: dict(
            id=name, place=name, point=POINT, kind={"甲馆": "museum", "乙馆": "museum",
                                                   "丙园": "park"}.get(name, "place")))
        discovery = dict(items={"a": dict(place="甲店", kind="bookstore")},
                         reserves={}, endpointIds=("起点", "终点"),
                         now=instant("2026-12-24T13:00+08:00"), rail=True)
        intent = dict(day="明天", start="两点", deadline="五点", origin="起点", destination="终点",
                      bookstore="must", prefer="none")
        self.session = OutingSession(discovery, intent, self.provider, locate=self.locate)

    def edit(self, command):
        rev = self.session.revision
        return self.session.edit(command, rev, str(rev))

    def test_three_stops_order_swap_and_undo(self):
        self.edit("加入甲馆")
        self.edit("再去丙园")
        result = self.edit("先去丙园，再去甲店，再去甲馆")
        self.assertEqual(result["suggestion"]["names"][1:-1], ["丙园", "甲店", "甲馆"])
        replaced = self.edit("把甲馆换成乙馆")
        self.assertEqual(replaced["suggestion"]["names"][1:-1], ["丙园", "甲店", "乙馆"])
        restored = self.edit("撤销")
        self.assertEqual(restored["suggestion"]["names"], result["suggestion"]["names"])
        self.edit("恢复自动排序")
        self.assertFalse(self.session.state["sequence"])

    def test_other_landmark_and_scoped_stay(self):
        self.edit("加一站古桥")
        result = self.edit("书店停留30分钟")
        self.assertIn("古桥", result["suggestion"]["names"])
        self.assertEqual(self.session.state["stays"], {"bookstore": 30})
        with self.assertRaises(ValueError):
            self.edit("先去古桥再去古桥")
        self.edit("古桥停留45分钟")
        self.assertEqual(self.session.state["stays"]["place"], 45)
        with self.assertRaisesRegex(ValueError, "必去"):
            self.edit("移除古桥")
        self.edit("古桥改为可选")
        self.assertNotIn("古桥", self.edit("移除古桥")["suggestion"]["names"])
        self.assertIn("古桥", self.edit("撤销")["suggestion"]["names"])

    def test_unsafe_unresolved_or_duplicate(self):
        for command in ("加入我家", "加入13812345678", "加入甲馆，然后少走路"):
            with self.assertRaises(ValueError):
                self.edit(command)
        self.locate.assert_not_called()
        for command in ("加入起点", "把甲店换成甲馆"):
            with self.assertRaises(ValueError):
                self.edit(command)
        self.locate.side_effect = None
        self.locate.return_value = dict(reason="ambiguous", name="甲馆", options=[])
        with self.assertRaisesRegex(ValueError, "同名"):
            self.edit("加入甲馆")
        self.assertEqual(self.session.revision, 0)
        self.provider.add_point.assert_not_called()

    def test_confirm_deadline_keeps_all_stops_and_buffer(self):
        self.edit("最晚15:20")
        with self.assertRaisesRegex(ValueError, "15:50"):
            self.edit("加入甲馆")
        self.assertEqual(self.session.revision, 1)
        self.assertNotIn("甲馆", self.session.current()["suggestion"]["names"])
        repaired = self.edit("接受建议")
        self.assertEqual(repaired["deadline"][11:16], "15:50")
        self.assertEqual(repaired["suggestion"]["route"]["slack"], 0)
        self.assertIn("甲馆", repaired["suggestion"]["names"])
        self.assertEqual(self.edit("撤销")["deadline"][11:16], "15:20")
        self.locate.assert_called_once()

    def test_walk_limit_repair_and_expiry(self):
        with self.assertRaisesRegex(ValueError, "750 米"):
            self.edit("步行最多100米")
        self.assertIsNone(self.session.current()["maxWalk"])
        result = self.edit("接受建议")
        self.assertEqual(result["maxWalk"], 750)
        self.assertEqual(result["suggestion"]["walkMeters"], 750)
        with self.assertRaises(ValueError):
            self.edit("步行最多100米")
        self.edit("取消步行上限")
        with self.assertRaisesRegex(ValueError, "没有待确认"):
            self.edit("接受建议")

    def test_missing_transport_no_relaxation(self):
        self.provider.block = "poi-甲馆"
        with self.assertRaises(ValueError):
            self.edit("加入甲馆")
        self.assertIsNone(self.session.pending)
        self.assertNotIn("poi-甲馆", self.session.state["pool"])

    @patch("routes.beijing_places.time.sleep")
    @patch("routes.beijing_places.search_page")
    def test_map_adapter(self, search, sleep):
        search.return_value = [dict(id="one", name="甲馆", type="文化;博物馆", adcode="110101",
                                    adname="东城区", address="甲路", location="116.4,39.9")]
        row = resolve("东城区甲馆", "fixture")
        self.assertEqual(row["kind"], "museum")
        modes = BeijingModes({}, "fixture")
        modes.add_point("poi-one", row["point"])
        self.assertEqual(modes.points["poi-one"], modes.walk._points["poi-one"])
        with self.assertRaises(ValueError):
            modes.add_point("poi-one", dict(POINT, lon=116.5))
