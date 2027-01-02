import unittest

from memory.extract import extract_draft, extract_place_mentions


def source(source_id, text=None, *, source_type="text", assets=None):
    return {
        "sourceId": source_id,
        "sourceType": source_type,
        "rawText": text,
        "assets": [],
        "assetIds": list(assets or []),
    }


class ExtractDraftTests(unittest.TestCase):
    def test_place_negation_and_generic_category_are_distinguished(self):
        src = source(
            "s1",
            "杭州｜上午去北山街，灵隐寺这次没去，下午留给书店",
        )
        draft = extract_draft([src], {})
        self.assertEqual([p["place"] for p in draft["proposals"]], ["北山街"])
        proposal = draft["proposals"][0]
        self.assertEqual(proposal["statusHint"], "candidate")
        self.assertEqual(proposal["claims"][0]["field"], "place")
        evidence = proposal["claims"][0]["evidence"][0]
        self.assertEqual(evidence["kind"], "quote")
        self.assertEqual(evidence["sourceId"], "s1")
        self.assertIn("北山街", evidence["snippet"])
        self.assertEqual(
            [item["place"] for item in draft["excluded"]], ["灵隐寺"]
        )
        self.assertEqual(draft["excluded"][0]["reason"], "negated")
        self.assertEqual(draft["cityHints"][0]["city"], "杭州")

    def test_booking_suggestion_and_cancellation_are_not_confused(self):
        book_src = source("s1", source_type="screenshot", assets=["a1"])
        assets = {"a1": {"assetId": "a1", "kind": "image",
                         "observedAt": "2026-12-20T10:00:00+08:00"}}
        chunks = [
            {
                "sourceId": "s1",
                "assetId": "a1",
                "page": 1,
                "blocks": [
                    {"rawText": "展览馆 预约成功", "box": [10, 10, 200, 40]},
                    {"rawText": "12月21日 14:00 入场", "box": [10, 50, 200, 80]},
                ],
            }
        ]
        draft = extract_draft([book_src], assets, ocr_chunks=chunks)
        proposal = draft["proposals"][0]
        self.assertEqual(proposal["place"], "展览馆")
        self.assertEqual(proposal["statusHint"], "planned")
        self.assertIsNone(proposal.get("startAt"))
        fields = {claim["field"]: claim for claim in proposal["claims"]}
        self.assertIn("booking", fields)
        self.assertIn("time", fields)
        self.assertIn("12月21日", fields["time"]["value"])
        self.assertIn("14:00", fields["time"]["value"])
        # Place evidence points at the line with the place; time evidence
        # points at the line with the time.
        place_box = fields["place"]["evidence"][0]["locator"]["box"]
        time_box = fields["time"]["evidence"][0]["locator"]["box"]
        self.assertEqual(place_box, [10.0, 10.0, 200.0, 40.0])
        self.assertEqual(time_box, [10.0, 50.0, 200.0, 80.0])
        self.assertEqual(fields["place"]["evidence"][0]["locator"]["page"], 1)
        self.assertTrue(any("不作为出行时间" in item["reason"]
                            for item in draft["unknowns"]))

        suggest = extract_draft([
            source("s2", "建议 14 点去 湖边书屋")
        ], {})
        suggestion = suggest["proposals"][0]
        self.assertEqual(suggestion["statusHint"], "candidate")
        self.assertNotIn("booking", [c["field"] for c in suggestion["claims"]])
        self.assertIn("14 点", [c["value"] for c in suggestion["claims"]
                               if c["field"] == "time"])

        cancel_src = source("s3", source_type="screenshot", assets=["a2"])
        cancel = extract_draft(
            [cancel_src],
            {"a2": {"assetId": "a2", "kind": "image"}},
            ocr_chunks=[{
                "sourceId": "s3", "assetId": "a2", "page": 1,
                "blocks": [{"rawText": "展览馆 预约已取消",
                            "box": [10, 10, 200, 40]}],
            }],
        )
        cancelled = cancel["proposals"][0]
        self.assertEqual(cancelled["statusHint"], "cancelled")
        booking = next(c for c in cancelled["claims"] if c["field"] == "booking")
        self.assertEqual(booking["value"], "已取消")

    def test_advisory_booking_phrase_does_not_become_a_booking(self):
        draft = extract_draft([
            source("s1", "攻略建议提前预约湖边书屋，14 点去")
        ], {})
        proposal = draft["proposals"][0]
        self.assertEqual(proposal["statusHint"], "candidate")
        self.assertNotIn("booking", [c["field"] for c in proposal["claims"]])

    def test_wishes_become_intents_not_visits(self):
        draft = extract_draft([source("s1", "想找个地方听雨")], {})
        self.assertEqual(draft["proposals"], [])
        intent = draft["intents"][0]
        self.assertIn("听雨", intent["conditions"])
        self.assertEqual(intent["purpose"], "experience")
        self.assertEqual(intent["scope"], "this_trip")

        light = extract_draft([
            source("s2", "我是陪朋友去的，我喜欢的是窗边的光")
        ], {})
        self.assertEqual(light["proposals"], [])
        intent = light["intents"][0]
        self.assertEqual(intent["statement"], "我喜欢的是窗边的光")
        self.assertIn("窗边光", intent["conditions"])
        self.assertEqual(intent["purpose"], "photography")

        keep = extract_draft([source("s3", "这站不去了，但合照还想拍")], {})
        self.assertEqual(keep["proposals"], [])
        self.assertTrue(any("合照" in i["conditions"] for i in keep["intents"]))

    def test_no_text_image_stays_unprocessed_and_url_bookmark_is_kept(self):
        image = source("s1", source_type="image", assets=["a1"])
        draft = extract_draft([image], {"a1": {"assetId": "a1", "kind": "image"}})
        self.assertEqual(draft["proposals"], [])
        self.assertFalse(draft["bookmarkOnly"])
        self.assertTrue(any(item["field"] == "text" for item in draft["unknowns"]))

        link = source("s2", "https://example.invalid/note", source_type="link")
        draft = extract_draft([link], {})
        self.assertEqual(draft["proposals"], [])
        self.assertTrue(draft["bookmarkOnly"])
        self.assertTrue(any("补截图" in item["reason"] for item in draft["unknowns"]))

    def test_photo_metadata_time_is_used_but_screenshot_time_is_not(self):
        photo = source("s1", "去了湖边书屋", source_type="image", assets=["a1"])
        assets = {"a1": {"assetId": "a1", "kind": "image",
                         "observedAt": "2026-12-20T09:00:00+08:00"}}
        draft = extract_draft([photo], assets)
        proposal = draft["proposals"][0]
        self.assertEqual(proposal["startAt"], "2026-12-20T09:00:00+08:00")
        time_claim = next(c for c in proposal["claims"] if c["field"] == "time")
        self.assertEqual(time_claim["evidence"][0]["kind"], "metadata")

        shot = source("s2", "去了湖边书屋", source_type="screenshot", assets=["a2"])
        draft = extract_draft(
            [shot],
            {"a2": {"assetId": "a2", "kind": "image",
                    "observedAt": "2026-12-20T09:00:00+08:00"}},
        )
        proposal = draft["proposals"][0]
        self.assertNotIn("startAt", proposal)
        self.assertNotIn("time", [c["field"] for c in proposal["claims"]])
        self.assertTrue(any(item["field"] == "time" for item in draft["unknowns"]))

    def test_place_hints_keep_same_name_branches_as_candidates(self):
        draft = extract_draft(
            [source("s1", "去了湖边书屋")],
            {},
            place_hints={"湖边书屋": ["湖边书屋(湖滨店)", "湖边书屋(南山店)"]},
        )
        proposal = draft["proposals"][0]
        self.assertEqual(
            proposal["placeCandidates"],
            ["湖边书屋(湖滨店)", "湖边书屋(南山店)"],
        )
        self.assertTrue(any(item["field"] == "place" for item in draft["unknowns"]))

    def test_place_mention_offsets_point_inside_sentence(self):
        text = "上午去北山街"
        mentions = extract_place_mentions(text)
        self.assertEqual(mentions[0][0], "北山街")
        start, end = mentions[0][1], mentions[0][2]
        self.assertIn("北山街", text[start:end])


if __name__ == "__main__":
    unittest.main()
