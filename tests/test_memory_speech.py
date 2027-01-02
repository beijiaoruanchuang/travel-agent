import io
import os
import subprocess
import unittest
import uuid
import wave
from pathlib import Path
from unittest.mock import patch

from memory.media import FFmpegMedia, find_ffmpeg
from memory.speech import SpeechError, VoskSpeech, find_vosk_model


def make_wav(rate=16000, seconds=0.5):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


class SpeechBoundaryTests(unittest.TestCase):
    def test_missing_model_fails_explicitly(self):
        with patch("memory.speech.find_vosk_model", return_value=None):
            with self.assertRaises(SpeechError) as raised:
                VoskSpeech()
        self.assertEqual(raised.exception.code, "SPEECH_MODEL_MISSING")

    def test_wav_validation_and_fake_recognizer(self):
        class FakeRecognizer:
            def __init__(self):
                self.frames = []

            def AcceptWaveform(self, data):
                self.frames.append(data)
                return False

            def FinalResult(self):
                return '{"text": "我喜欢窗边的光"}'

        created = {}

        def factory(model, rate):
            recognizer = FakeRecognizer()
            created["recognizer"] = recognizer
            created["rate"] = rate
            return recognizer

        adapter = VoskSpeech(model=object(), recognizer_factory=factory)
        result = adapter.transcribe_wav(make_wav())
        self.assertEqual(result["text"], "我喜欢窗边的光")
        self.assertEqual(created["rate"], 16000)
        self.assertEqual(len(b"".join(created["recognizer"].frames)), 16000)
        with self.assertRaises(SpeechError) as raised:
            adapter.transcribe_wav(b"not a wav")
        self.assertEqual(raised.exception.code, "INVALID_AUDIO")
        with self.assertRaises(SpeechError) as raised:
            adapter.transcribe_wav(make_wav(rate=8000))
        self.assertEqual(raised.exception.code, "INVALID_AUDIO")

    @unittest.skipUnless(find_ffmpeg(), "ffmpeg is not installed")
    def test_transcribe_real_speech_if_vosk_installed(self):
        if find_vosk_model() is None:
            self.skipTest("Vosk model not installed")
        try:
            adapter = VoskSpeech()
        except SpeechError as error:
            self.skipTest(f"Vosk not installed: {error.code}")
        configured = os.environ.get("VOSK_TEST_WAV")
        if configured and Path(configured).is_file():
            result = adapter.transcribe_wav(Path(configured).read_bytes())
            self.assertIsInstance(result["text"], str)
            self.assertTrue(result["text"])
            self.assertEqual(result["model"], "vosk")
            return
        directory = Path(__file__).resolve().parent / "_speech_engine_tmp"
        directory.mkdir(exist_ok=True)
        wav_path = directory / (uuid.uuid4().hex + ".wav")
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            "$v=$s.GetInstalledVoices()|Where-Object{$_.VoiceInfo.Culture.Name -like 'zh-*'}|Select-Object -First 1;"
            "if($v){$s.SelectVoice($v.VoiceInfo.Name)};"
            f"$s.SetOutputToWaveFile('{wav_path}');"
            "$s.Speak('我喜欢窗边的光');$s.Dispose()"
        )
        try:
            completed = subprocess.run(
                ["powershell", "-NoProfile", "-Command", script],
                capture_output=True, text=True, timeout=30,
            )
            if completed.returncode != 0 or not wav_path.is_file() or wav_path.stat().st_size == 0:
                self.skipTest("Windows speech synthesis is unavailable")
            result = adapter.transcribe_media(
                wav_path.read_bytes(),
                ffmpeg=FFmpegMedia(workdir=directory),
            )
            self.assertIsInstance(result["text"], str)
            self.assertTrue(result["text"])
            self.assertIn("窗", result["text"])
        finally:
            try:
                wav_path.unlink()
            except OSError:
                pass
            try:
                directory.rmdir()
            except OSError:
                pass


if __name__ == "__main__":
    unittest.main()
