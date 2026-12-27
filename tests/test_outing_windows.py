import unittest
from unittest.mock import patch

from routes.outing_chat import OutingSession, display
from routes.providers import instant
from test_outing_chat import Snapshot


class Admission(unittest.TestCase):
    def session(self, *, extra=False, **item):
        items = {"m": dict(place="甲馆", kind="museum", **item)}
        if extra:
            items["b"] = dict(place="乙店", kind="bookstore")
        discovery = dict(items=items, reserves={"n": dict(place="丙馆", kind="museum")},
                         now=instant("2026-12-24T13:00+08:00"), rail=True)
        intent = dict(day="明天", start="两点", deadline="五点", origin="起点", destination="终点",
                      museum="must", bookstore="wish" if extra else "none", prefer="none")
        self.s = OutingSession(discovery, intent, Snapshot())
        return self.s.current()["suggestion"]

    def edit(self, command):
        rev = self.s.revision
        return self.s.edit(command, rev, str(rev))

    def test_wait_open_queue_admission_and_closing(self):
        self.session()
        result = self.edit("甲馆营业14:20-15:00，博物馆排队10分钟，甲馆预约14:40至14:50")
        pick = result["suggestion"]
        stage = pick["route"]["timeline"][0]
        self.assertEqual((stage["arrival"][11:16], stage["begin"][11:16], stage["departure"][11:16]),
                         ("14:10", "14:40", "15:00"))
        self.assertEqual((stage["queue"], stage["wait"]), (10, 20))
        self.assertEqual(pick["visits"][0]["entryMargin"], 10)
        with patch("builtins.print") as out:
            display(result)
        self.assertIn("另等 20 分钟", str(out.call_args_list))
        with self.assertRaisesRegex(ValueError, "闭馆"):
            self.edit("甲馆停留21分钟")
        self.assertIsNone(self.s.pending)
        self.assertEqual(self.s.revision, 1)

    def test_last_admission_inclusive_not_departure(self):
        self.session()
        result = self.edit("预约14:15-14:30，排队20分钟")
        self.assertEqual(result["suggestion"]["visits"][0]["entryMargin"], 0)
        with self.assertRaisesRegex(ValueError, "入场"):
            self.edit("排队多了1分钟")
        self.assertIsNone(self.s.pending)
        self.assertEqual(self.s.state["queues"]["m"], 20)

    def test_exact_booking_and_replacement(self):
        self.session()
        self.edit("博物馆预约14:30")
        for command in ("换一个博物馆", "排队21分钟"):
            with self.assertRaises(ValueError):
                self.edit(command)
        self.edit("甲馆解除预约限制")
        other = self.edit("换一个博物馆")["suggestion"]["visits"][0]
        self.assertEqual(other["place"], "丙馆")
        self.assertNotIn("admission", other)
        self.edit("撤销")
        self.assertIn("admission", self.edit("撤销")["suggestion"]["visits"][0])

    def test_protect_booking_and_reorder(self):
        self.session(extra=True)
        before = self.edit("甲馆预约14:40-14:50")["suggestion"]
        self.assertEqual(before["names"][1:3], ["乙店", "甲馆"])
        after = self.edit("甲馆排队多了40分钟")["suggestion"]
        self.assertEqual(after["names"][1:3], ["甲馆", "乙店"])
        self.assertEqual(after["route"]["timeline"][0]["begin"][11:16], "14:50")
        self.assertEqual(after["arrival"][11:16], "16:00")
        self.assertEqual(after["route"]["buffered"][11:16], "16:30")
        self.assertEqual(after["route"]["slack"], 30)
        self.assertEqual(self.edit("撤销")["suggestion"]["names"], before["names"])

    def test_drop_only_optional_and_report(self):
        self.session(extra=True)
        self.edit("乙店预约14:40-15:30")
        with self.assertRaisesRegex(ValueError, "预约"):
            self.edit("不去书店了")
        self.edit("乙店解除预约限制")
        result = self.edit("甲馆排队增加80分钟")
        self.assertEqual(result["removedVisits"], ["乙店"])
        self.assertEqual(result["suggestion"]["route"]["slack"], 20)

    def test_hours_scope_and_clear_override(self):
        for day, hours in (("2026-12-24", "14:00-14:15"), ("2026-12-25", "20:00-02:00"),
                           ("2026-12-25", "09:00-12:00 13:00-17:00")):
            pick = self.session(hoursDate=day, hours=hours)
            self.assertNotIn("openingHours", pick["visits"][0])
        self.session(hoursDate="2026-12-25", hours="14:00-15:00")
        self.edit("营业14:10-16:00")
        visit = self.edit("清除营业时间")["suggestion"]["visits"][0]
        self.assertEqual(visit["openingHours"], ["14:00", "15:00"])
        self.assertEqual(visit["hoursSource"], "地图当日参考")

    def test_invalid_or_ambiguous_turn_is_atomic(self):
        self.session(extra=True)
        for command in ("排队40分钟", "甲馆预约15:00-14:00", "乙店营业23:30-02:00",
                        "甲馆排队减少1分钟", "甲馆预约14:70", "甲馆排队20分钟，甲馆排队10分钟"):
            with self.subTest(command=command), self.assertRaises(ValueError):
                self.edit(command)
        self.assertEqual(self.s.revision, 0)
        self.assertFalse(self.s.state["queues"])

    def test_window_equivalence(self):
        from datetime import timedelta
        from itertools import product
        from routes.outing_windows import apply_window

        def at(minutes):
            return instant("2026-12-25T14:00+08:00") + timedelta(minutes=minutes)

        cases = product(range(0, 91, 5), [0, 5, 20, 40], [5, 20, 60], [0, 15, 45],
                        [60, 80, 120], [10, 30, 50], [30, 50, 70])
        for arrival, queue, stay, opens, closes, first, last in cases:
            if first > last:
                continue
            stop = dict(stopId="m", stay=stay)
            state = dict(queues={"m": queue}, hours={"m": (at(opens), at(closes))},
                         bookings={"m": (at(first), at(last))})
            apply_window(stop, state)
            begin = max(max(arrival, opens) + queue, first)
            expected = begin <= last and begin + stay <= closes
            clock = max(at(arrival), instant(stop["opensAt"])) + timedelta(minutes=queue)
            valid = True
            if "appointment" in stop:
                target = instant(stop["appointment"])
                valid = clock <= target
                clock = max(clock, target)
            valid = valid and clock + timedelta(minutes=stay) <= instant(stop["closesAt"])
            self.assertEqual(valid, expected)
            if valid:
                self.assertEqual(clock, at(begin))
