import unittest
from unittest.mock import patch

from routes.beijing_outing import demo, summary
from routes.beijing_places import resolve, nearby
from routes.outing_intent import Clarify, extract
from routes.place_search import SearchError, search_page

REQUEST = "明天下午两点从望京SOHO出发，想去附近的公园，五点前到北京朝阳站，尽量少走路"
DATA = dict(day="明天", start="两点", deadline="五点", bookstore="none", cafe="none",
            park="wish", prefer="less_walk", unsupported=False)
INTENT = dict(DATA, origin="望京SOHO", destination="北京朝阳站")
ROW = dict(id="one", name="同名店", adname="朝阳区", adcode="110105", location="116.45,39.99")
POINT = dict(crs="GCJ-02", lon=116.45, lat=39.99)


class DynamicInput(unittest.TestCase):
    @patch("routes.outing_intent.silicon_json", return_value=DATA)
    def test_endpoints_stay_local(self, model):
        self.assertEqual(extract(REQUEST, "test"), INTENT)
        payload = model.call_args.args[-1]["request"]
        self.assertNotIn("望京SOHO", payload)
        self.assertNotIn("北京朝阳站", payload)
        self.assertIn("公园", payload)

    @patch("routes.outing_intent.silicon_json")
    def test_ambiguous_or_private_before_model(self, model):
        for name in ("我家", "北京朝阳站"):
            with self.assertRaises(Clarify):
                extract(REQUEST.replace("望京SOHO", name), "test")
        model.assert_not_called()

    @patch("routes.outing_intent.silicon_json")
    def test_extra_categories(self, model):
        model.return_value = dict(DATA, gallery="must", tea="wish")
        with self.assertRaises(Clarify):
            extract(REQUEST.replace("公园", "公园、茶馆、必须去美术馆"), "test")

    @patch("routes.place_search.HTTPSConnection")
    def test_around_query(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = b'{"status":"1","pois":[]}'
        search_page("北京市", "公园", "test", center=POINT)
        path = connection.return_value.request.call_args.args[1]
        self.assertTrue(path.startswith("/v5/place/around?"))
        self.assertIn("radius=1800", path)
        with self.assertRaises(ValueError):
            search_page("北京市", "公园", "test", center=dict(POINT, crs="WGS84"))


@patch("routes.beijing_places.time.sleep")
@patch("routes.beijing_places.search_page")
class DynamicPlaces(unittest.TestCase):
    def test_same_name_and_district(self, search, sleep):
        search.return_value = [ROW, dict(ROW, id="two", adname="海淀区", adcode="110108"),
                               dict(ROW, id="outside", adcode="120101")]
        self.assertIn("多个同名", summary(resolve("同名店", "test")))
        self.assertEqual(resolve("海淀区同名店", "test")["id"], "two")
        self.assertEqual(resolve("同名", "test")["reason"], "unmatched")

    def test_unavailable(self, search, sleep):
        search.side_effect = SearchError("timeout")
        result = nearby(INTENT, "test")
        self.assertEqual(result["reason"], "search_failed")
        search.assert_called_once()

    def test_scope_and_type(self, search, sleep):
        search.side_effect = [[dict(ROW, name=INTENT["origin"])],
                              [dict(ROW, id="end", name=INTENT["destination"], type="火车站")],
                              [dict(ROW, id="shop", name="公园商店", type="购物服务"),
                               dict(ROW, id="valid", name="样例公园", type="风景名胜;公园广场;公园")]]
        data = nearby(INTENT, "test")
        self.assertTrue(data["rail"])
        self.assertEqual(list(data["items"]), ["poi-valid"])
        self.assertEqual(search.call_args.kwargs["center"], POINT)

    @patch("routes.beijing_outing.BeijingModes")
    def test_required_missing_never_falls_back(self, modes, search, sleep):
        search.side_effect = [[dict(ROW, name=INTENT["origin"])],
                              [dict(ROW, id="end", name=INTENT["destination"])], []]
        modes.return_value.errors = set()
        result = demo("test", REQUEST, intent=dict(INTENT, park="must"))
        self.assertEqual(result["unmetRequired"], ["park"])
        self.assertIn("公园", summary(result))
        modes.return_value.choices.assert_not_called()
