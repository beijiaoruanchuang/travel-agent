import unittest

from memory.ocr import normalize_ocr_text, postprocess_ocr


class OcrPostprocessTests(unittest.TestCase):
    def test_normalizes_full_width_spacing_and_keeps_raw_snippet(self):
        self.assertEqual(
            normalize_ocr_text("　北山街   上午去\n\n灵隐寺　这次没去\n"),
            "北山街 上午去\n灵隐寺 这次没去",
        )
        self.assertEqual(normalize_ocr_text("７：００　入场"), "7:00 入场")
        with self.assertRaises(ValueError):
            normalize_ocr_text(None)

    def test_restores_chunk_offsets_and_merges_overlap(self):
        chunks = [
            {
                "sourceId": "s1",
                "assetId": "a1",
                "page": 1,
                "offsetY": 0,
                "blocks": [
                    {"text": "北山街 上午去", "box": [10, 90, 200, 120],
                     "confidence": 0.9},
                    {"text": "灵隐寺这次没去", "box": [10, 130, 220, 160],
                     "confidence": 0.8},
                ],
            },
            {
                "sourceId": "s1",
                "assetId": "a1",
                "page": 1,
                "offsetY": 100,
                "blocks": [
                    {"text": "北山街 上午去", "box": [10, 0, 200, 30],
                     "confidence": 0.95},
                    {"text": "下午留给书店", "box": [10, 40, 200, 70],
                     "confidence": 0.9},
                ],
            },
        ]
        result = postprocess_ocr(chunks)
        self.assertEqual(result["chunkCount"], 2)
        self.assertEqual(len(result["blocks"]), 3)
        self.assertEqual(
            [block["text"] for block in result["blocks"]],
            ["北山街 上午去", "灵隐寺这次没去", "下午留给书店"],
        )
        merged = result["blocks"][0]
        self.assertEqual(merged["box"], [10.0, 90.0, 200.0, 130.0])
        self.assertEqual(merged["confidence"], 0.95)
        self.assertEqual(merged["page"], 1)
        self.assertEqual(merged["assetId"], "a1")
        self.assertEqual(result["blocks"][2]["box"], [10.0, 140.0, 200.0, 170.0])

    def test_reading_order_and_line_grouping(self):
        chunks = [
            {
                "page": 2,
                "blocks": [{"text": "第二页", "box": [10, 10, 100, 40]}],
            },
            {
                "page": 1,
                "blocks": [
                    {"text": "右侧", "box": [120, 10, 200, 40]},
                    {"text": "左侧", "box": [10, 10, 100, 40]},
                    {"text": "下一行", "box": [10, 60, 100, 90]},
                ],
            },
        ]
        result = postprocess_ocr(chunks)
        self.assertEqual(
            [block["text"] for block in result["blocks"]],
            ["左侧", "右侧", "下一行", "第二页"],
        )
        self.assertEqual([line["page"] for line in result["lines"]], [1, 1, 2])
        self.assertEqual(result["lines"][0]["text"], "左侧 右侧")

    def test_different_text_does_not_merge_and_invalid_input_fails(self):
        chunks = [
            {
                "page": 1,
                "blocks": [
                    {"text": "建议 14 点去", "box": [10, 10, 200, 40]},
                    {"text": "预约成功", "box": [10, 12, 200, 42]},
                ],
            }
        ]
        self.assertEqual(len(postprocess_ocr(chunks)["blocks"]), 2)
        with self.assertRaises(ValueError):
            postprocess_ocr([{"page": 1, "blocks": [{"text": "x", "box": [0, 0, 0, 10]}]}])
        with self.assertRaises(ValueError):
            postprocess_ocr("not a list")
        with self.assertRaises(ValueError):
            postprocess_ocr([{"page": 0, "blocks": []}])


if __name__ == "__main__":
    unittest.main()
