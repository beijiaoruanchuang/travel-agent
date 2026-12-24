import unittest
from datetime import date, datetime
from unittest.mock import Mock, patch

from routes.experience_graph import GRAPH
from routes.outing_chat import OutingSession
from routes.beijing_outing import outing_plan, preview
from routes.outing_evidence import VisitReview, notes
from routes.providers import instant
from routes.transit import BEIJING
from test_outing_chat import Snapshot


class GuideTests(unittest.TestCase):
    day = date(2026, 12, 25)
    park = dict(place="和趣园", address="望京街10号", district="朝阳区", kind="park")

    def test_disputed_address_display_only(self):
        self.assertFalse(GRAPH.lookup(self.park, self.day)["evidence"])
        self.assertIn("核对", GRAPH.reference(self.park, self.day)["activity"])
        self.assertIsNone(GRAPH.reference(dict(self.park, address="望京街100号"), self.day))
        self.assertIsNone(GRAPH.reference(self.park, date(2027, 3, 24)))

    def test_verified_guide(self):
        item = dict(self.park, place="望京体育公园", address="望京湖光中街")
        evidence = GRAPH.lookup(item, self.day)["evidence"]
        pick = dict(visits=[dict(place=item["place"], evidence=evidence, requested="wish")],
                    basis=[dict(feature="jogging")])
        view = "".join(notes(pick))
        self.assertIn("已确认偏好", view)
        self.assertIn("慢跑道", view)
        self.assertIn("https://yllhj.beijing.gov.cn", view)

    def test_verified_feature_can_change_route_but_disputed_one_cannot(self):
        items = {"a": self.park, "b": dict(self.park, place="望京体育公园", address="望京湖光中街")}
        plan, context = outing_plan(dict(rail=True), items, instant("2026-12-25T14:00+08:00"),
                                    instant("2026-12-25T15:30+08:00"))
        ref = dict(owner="demo", hypothesisId="h", revision=1)
        memory = dict(ref, status="enabled", confirmed=True, scope="this_trip", tripId="outing",
                      companionScope="solo", useScope="outing", evidenceIds=["fixture"])

        def pick(tag, status):
            return preview(plan, context, items, Snapshot(), [dict(memory, status=status)],
                           [dict(ref, feature=tag, label=tag)])["suggestion"]

        self.assertEqual(pick("jogging", "disabled")["visits"][0]["sourceId"], "a")
        chosen = pick("jogging", "enabled")
        self.assertEqual(chosen["visits"][0]["sourceId"], "b")
        self.assertIn("慢跑道", str(list(notes(chosen))))
        self.assertFalse(pick("rest", "enabled")["basis"])

    @patch("routes.source_review.search_references", return_value={"refs": []})
    def test_swap_undo_and_cache(self, search):
        other = dict(self.park, place="望京伯爵城中央公园", address="望京街7号")
        discovery = dict(items={"a": self.park}, reserves={"b": other},
                         now=instant("2026-12-24T13:00+08:00"), rail=True)
        intent = dict(day="明天", start="两点", deadline="五点", park="wish", prefer="none")
        session = OutingSession(discovery, intent, Snapshot(), review=VisitReview("fixture"))
        original = list(notes(session.current()["suggestion"]))
        swapped = list(notes(session.edit("换一个", 0, "swap")["suggestion"]))
        self.assertIn("园林局", str(original))
        self.assertNotIn("园林局", str(swapped))
        self.assertIn("携程", str(swapped))
        self.assertNotIn("必去", str(swapped))
        self.assertEqual(original, list(notes(session.edit("撤销", 1, "undo")["suggestion"])))
        session.edit("少走路", 2, "walk")
        self.assertEqual(search.call_count, 2)
        search.assert_called_with("北京市", "望京伯爵城中央公园", "fixture", experience=True, category="park")

    @patch("routes.source_review.search_references")
    def test_exact_approval_and_identity(self, search):
        url = "https://example.invalid/guide"
        row = dict(url=url, title="和趣园", snippet="望京街10号。周二上午很安静。",
                   date=datetime.now(BEIJING).date().isoformat())
        model = Mock(return_value=dict(claims=[dict(id=0, topic="quiet", stance="positive",
                                                   when="周二上午", quote="周二上午很安静。")]))
        visit = dict(sourceId="a", place="和趣园", requested="must", evidence=[])
        pick = dict(visits=[visit])
        for urls, rows in [([], [row]), ([url+"2"], [row]), ([url], [row, row]),
                           ([url], [dict(row, snippet="很安静")]),
                           ([url], [dict(row, date="2020-01-01")])]:
            search.return_value = {"refs": rows}
            VisitReview("fixture", model=model, approved_urls=urls).attach(pick, {"a": self.park})
            model.assert_not_called()
        search.return_value = {"refs": [row]}
        VisitReview("fixture", model=model, approved_urls=[url]).attach(pick, {"a": self.park})
        model.assert_called_once()
        self.assertIn("模型标注待核对", str(list(notes(pick))))
        self.assertNotIn("很安静", str(pick))

    @patch("routes.source_review.search_references", return_value={"refs": []})
    def test_distinct_stops_budget(self, search):
        review = VisitReview("fixture")
        for name in ("a", "b", "c"):
            v = dict(sourceId=name)
            review.attach(dict(visits=[v]), {name: self.park})
        self.assertEqual(search.call_count, 2)
        self.assertEqual(v["web"]["status"], "budget_exhausted")
