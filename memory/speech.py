"""B · Optional local speech transcription through Vosk.

The adapter is fully offline: it consumes already-selected WAV/PCM bytes (or
a selected media file through ffmpeg) and never uploads audio.  Vosk and its
Chinese model are optional local dependencies; missing pieces fail with a
stable error instead of silently switching to a cloud provider.
"""

from __future__ import annotations

import hashlib
import io
import os
import shutil
import sys
import tempfile
import uuid
import wave
from pathlib import Path
from typing import Any

from .media import FFmpegMedia, MediaError


class SpeechError(RuntimeError):
    """Stable error for the optional local speech adapter."""

    def __init__(self, code: str, message: str, details: Any = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        error: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            error["details"] = self.details
        return {"ok": False, "error": error}


def _vosk_module() -> Any:
    try:
        import vosk
        return vosk
    except ImportError:
        local = Path(__file__).resolve().parents[1] / ".tools" / "pylibs"
        if local.is_dir():
            if str(local) not in sys.path:
                sys.path.insert(0, str(local))
            try:
                import vosk
                return vosk
            except ImportError:
                pass
    raise SpeechError(
        "SPEECH_ENGINE_MISSING",
        "Vosk is not installed; install vosk or use the SiliconFlow audio adapter",
    )


def find_vosk_model() -> str | None:
    configured = os.environ.get("VOSK_MODEL_PATH")
    if configured and Path(configured).is_dir():
        return str(Path(configured))
    tools = Path(__file__).resolve().parents[1] / ".tools"
    if tools.is_dir():
        candidates = sorted(
            path for path in tools.glob("vosk-model*") if path.is_dir()
        )
        if candidates:
            return str(candidates[0])
    return None


def _ascii_model_copy(path: Path) -> str | None:
    """Vosk's Windows C API may not open a non-ASCII model path.

    Copy the already-installed model to an ASCII temporary directory once and
    reuse it by content-path hash.  Nothing leaves the machine.
    """
    if os.name != "nt" or str(path).isascii():
        return None
    target = Path(tempfile.gettempdir()) / (
        "tushiji-vosk-" + hashlib.sha1(str(path.resolve()).encode("utf-8")).hexdigest()[:12]
    )
    if target.is_dir():
        return str(target)
    temporary = target.with_name(target.name + "-tmp-" + uuid.uuid4().hex[:8])
    try:
        shutil.copytree(path, temporary)
        try:
            os.replace(temporary, target)
        except OSError:
            if not target.is_dir():
                raise
            shutil.rmtree(temporary, ignore_errors=True)
        return str(target)
    except OSError:
        shutil.rmtree(temporary, ignore_errors=True)
        return None


class VoskSpeech:
    """Offline Chinese speech recognition on a local Vosk model."""

    def __init__(
        self,
        model_path: str | Path | None = None,
        *,
        sample_rate: int = 16000,
        model: Any = None,
        recognizer_factory: Any = None,
    ):
        if type(sample_rate) is not int or sample_rate <= 0:
            raise ValueError("sample_rate must be a positive integer")
        self.sample_rate = sample_rate
        if model is None:
            path = str(model_path) if model_path is not None else find_vosk_model()
            if not path or not Path(path).is_dir():
                raise SpeechError(
                    "SPEECH_MODEL_MISSING",
                    "Vosk model directory was not found; set VOSK_MODEL_PATH",
                )
            vosk = _vosk_module()
            try:
                model = vosk.Model(path)
            except Exception as exc:
                fallback = _ascii_model_copy(Path(path))
                if fallback is None:
                    raise SpeechError(
                        "SPEECH_MODEL_INVALID", "Vosk could not load the model directory"
                    ) from exc
                try:
                    model = vosk.Model(fallback)
                except Exception as fallback_exc:
                    raise SpeechError(
                        "SPEECH_MODEL_INVALID", "Vosk could not load the model directory"
                    ) from fallback_exc
            self._vosk = vosk
        else:
            self._vosk = _vosk_module() if recognizer_factory is None else None
        self._model = model
        self._recognizer_factory = recognizer_factory

    def _recognizer(self) -> Any:
        if self._recognizer_factory is not None:
            return self._recognizer_factory(self._model, self.sample_rate)
        return self._vosk.KaldiRecognizer(self._model, self.sample_rate)

    def transcribe_wav(self, wav_bytes: bytes) -> dict[str, Any]:
        if not isinstance(wav_bytes, (bytes, bytearray)) or not wav_bytes:
            raise SpeechError("INVALID_AUDIO", "WAV bytes are required")
        try:
            with wave.open(io.BytesIO(bytes(wav_bytes)), "rb") as wav:
                channels = wav.getnchannels()
                width = wav.getsampwidth()
                rate = wav.getframerate()
                frames = wav.readframes(wav.getnframes())
        except (wave.Error, EOFError) as exc:
            raise SpeechError("INVALID_AUDIO", "audio must be a PCM WAV") from exc
        if channels != 1 or width != 2:
            raise SpeechError(
                "INVALID_AUDIO",
                "audio must be 16-bit mono PCM WAV (use ffmpeg to convert first)",
            )
        if rate != self.sample_rate:
            raise SpeechError(
                "INVALID_AUDIO",
                f"audio sample rate must be {self.sample_rate} Hz",
                {"sampleRate": rate, "expected": self.sample_rate},
            )
        recognizer = self._recognizer()
        chunk_size = 4000
        try:
            for start in range(0, len(frames), chunk_size):
                if recognizer.AcceptWaveform(frames[start:start + chunk_size]):
                    pass
            final = recognizer.FinalResult()
        except Exception as exc:
            raise SpeechError("SPEECH_FAILED", "Vosk could not transcribe the audio") from exc
        import json

        try:
            data = json.loads(final)
        except ValueError as exc:
            raise SpeechError("SPEECH_FORMAT", "Vosk returned an invalid result") from exc
        text = data.get("text", "") if isinstance(data, dict) else ""
        if not isinstance(text, str):
            text = ""
        return {"text": text.strip(), "model": "vosk"}

    def transcribe_media(
        self,
        media: bytes,
        *,
        ffmpeg: FFmpegMedia | None = None,
    ) -> dict[str, Any]:
        """Extract 16 kHz mono WAV from selected media and transcribe locally."""
        extractor = ffmpeg or FFmpegMedia()
        try:
            wav_bytes = extractor.extract_audio(
                media, sample_rate=self.sample_rate, channels=1
            )
        except MediaError:
            raise
        return self.transcribe_wav(wav_bytes)
