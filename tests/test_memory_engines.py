import base64
import importlib.util
import subprocess
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from memory.ocr import OcrEngineError, RapidOcr, TesseractOcr, find_tesseract
from memory.media import FFmpegMedia, MediaError, find_ffmpeg

PNG_1X1 = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


class EngineBoundaryTests(unittest.TestCase):
    def test_missing_tesseract_fails_explicitly(self):
        with patch("memory.ocr.find_tesseract", return_value=None):
            with self.assertRaises(OcrEngineError) as raised:
                TesseractOcr()
        self.assertEqual(raised.exception.code, "OCR_ENGINE_MISSING")

    def test_missing_ffmpeg_fails_explicitly(self):
        with patch("memory.media.find_ffmpeg", return_value=None):
            with self.assertRaises(MediaError) as raised:
                FFmpegMedia()
        self.assertEqual(raised.exception.code, "FFMPEG_MISSING")

    @unittest.skipUnless(
        importlib.util.find_spec("PIL") and importlib.util.find_spec("numpy"),
        "Pillow/numpy are optional local OCR dependencies",
    )
    def test_rapidocr_adapter_with_fake_engine(self):
        class FakeEngine:
            def __call__(self, array):
                return (
                    [
                        [[[0, 0], [30, 0], [30, 12], [0, 12]],
                         "展览馆 预约成功", 0.97],
                        [[[0, 20], [40, 20], [40, 32], [0, 32]],
                         "12月21日 14:00 入场", 0.93],
                    ],
                    [0.01],
                )

        adapter = RapidOcr(engine=FakeEngine())
        result = adapter.recognize(PNG_1X1, source_id="s1", asset_id="a1", page=2)
        self.assertEqual(len(result["chunks"]), 1)
        chunk = result["chunks"][0]
        self.assertEqual(chunk["sourceId"], "s1")
        self.assertEqual(chunk["page"], 2)
        self.assertEqual([b["rawText"] for b in chunk["blocks"]],
                         ["展览馆 预约成功", "12月21日 14:00 入场"])
        self.assertEqual(chunk["blocks"][0]["box"], [0.0, 0.0, 30.0, 12.0])
        self.assertEqual(chunk["blocks"][0]["confidence"], 0.97)
        self.assertEqual(len(result["ocr"]["blocks"]), 2)

    @unittest.skipUnless(
        importlib.util.find_spec("PIL") and importlib.util.find_spec("numpy"),
        "Pillow/numpy are optional local OCR dependencies",
    )
    def test_real_rapidocr_if_installed(self):
        try:
            adapter = RapidOcr()
        except OcrEngineError as error:
            self.skipTest(f"RapidOCR not installed: {error.code}")
        from PIL import Image, ImageDraw, ImageFont

        font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
        if not font_path.is_file():
            self.skipTest("Chinese font not available for synthetic OCR image")
        image = Image.new("RGB", (640, 160), "white")
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.truetype(str(font_path), 44)
        except OSError:
            self.skipTest("Chinese font could not be loaded")
        draw.text((20, 40), "展览馆 预约成功", fill="black", font=font)
        import io

        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        result = adapter.recognize(buffer.getvalue(), source_id="s1", asset_id="a1")
        text = " ".join(
            block["rawText"] for block in result["ocr"]["blocks"]
        )
        self.assertIn("展览馆", text)
        self.assertTrue(result["chunks"])

    @unittest.skipUnless(
        importlib.util.find_spec("PIL") and importlib.util.find_spec("numpy"),
        "Pillow/numpy are optional local OCR dependencies",
    )
    def test_real_rapidocr_to_reconstruct_pipeline_if_installed(self):
        try:
            adapter = RapidOcr()
        except OcrEngineError as error:
            self.skipTest(f"RapidOCR not installed: {error.code}")
        from PIL import Image, ImageDraw, ImageFont

        font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
        if not font_path.is_file():
            self.skipTest("Chinese font not available for synthetic OCR image")
        image = Image.new("RGB", (900, 240), "white")
        draw = ImageDraw.Draw(image)
        try:
            font = ImageFont.truetype(str(font_path), 52)
        except OSError:
            self.skipTest("Chinese font could not be loaded")
        draw.text((30, 40), "展览馆 预约成功", fill="black", font=font)
        draw.text((30, 130), "12月21日 14:00 入场", fill="black", font=font)
        import io

        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        recognized = adapter.recognize(
            buffer.getvalue(), source_id="source-1", asset_id="asset-1"
        )
        from memory import AgentService

        service = AgentService()
        service.execute(
            "capture",
            {
                "operationId": "c1",
                "baseRevision": 0,
                "owner": "u",
                "tripId": "demo",
                "sourceType": "screenshot",
                "assets": [
                    {"kind": "image", "uri": "cache://shot", "hash": "h1",
                     "observedAt": "2026-12-20T10:00:00+08:00"}
                ],
            },
        )
        result = service.execute(
            "reconstruct",
            {
                "operationId": "r1",
                "baseRevision": 1,
                "owner": "u",
                "tripId": "demo",
                "sourceIds": ["source-1"],
                "ocrChunks": recognized["chunks"],
            },
        )
        episode = result["data"]["episodes"][0]
        self.assertEqual(episode["place"], "展览馆")
        self.assertEqual(episode["status"], "planned")
        self.assertFalse(episode["share"])
        self.assertIn("booking", [claim["field"] for claim in result["data"]["claims"]])
        self.assertIsNone(episode.get("startAt"))

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg is not installed")
    def test_real_ffmpeg_audio_and_frames_if_installed(self):
        command = find_ffmpeg()
        directory = Path(__file__).resolve().parent / "_media_engine_tmp"
        directory.mkdir(exist_ok=True)
        prefix = directory / uuid.uuid4().hex
        wav = prefix.with_suffix(".wav")
        video = prefix.with_suffix(".mp4")
        try:
            subprocess.run(
                [command, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                 "-i", "sine=frequency=440:duration=1", "-ar", "16000", "-ac", "1",
                 str(wav)],
                check=True, timeout=30,
            )
            subprocess.run(
                [command, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                 "-i", "testsrc=size=160x120:rate=1:duration=2", "-f", "lavfi",
                 "-i", "sine=frequency=440:duration=2", "-shortest",
                 "-pix_fmt", "yuv420p", str(video)],
                check=True, timeout=30,
            )
            adapter = FFmpegMedia(workdir=directory)
            extracted = adapter.extract_audio(wav.read_bytes())
            self.assertTrue(extracted.startswith(b"RIFF"))
            frames = adapter.extract_frames(video.read_bytes(), max_frames=2)
            self.assertEqual(len(frames), 2)
            self.assertTrue(frames[0]["image"].startswith(b"\xff\xd8"))
            self.assertEqual([frame["timeMs"] for frame in frames], [0, 1000])
        finally:
            for path in (wav, video):
                try:
                    path.unlink()
                except OSError:
                    pass
            try:
                directory.rmdir()
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()
