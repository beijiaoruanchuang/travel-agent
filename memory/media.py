"""B · Optional local media adapters backed by ffmpeg.

Only explicitly selected media bytes are processed.  The adapters write
short-lived files in the system temp directory (never in the repository) and
never upload anything.  Missing ffmpeg fails explicitly; there is no silent
network fallback.
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import Any

MAX_MEDIA_BYTES = 256 * 1024 * 1024


class MediaError(RuntimeError):
    """Stable error for the optional local media adapter."""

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


def find_ffmpeg() -> str | None:
    configured = os.environ.get("FFMPEG_CMD")
    if configured and Path(configured).is_file():
        return str(Path(configured))
    discovered = shutil.which("ffmpeg")
    if discovered:
        return discovered
    tools = Path(__file__).resolve().parents[1] / ".tools"
    if tools.is_dir():
        for candidate in sorted(tools.rglob("ffmpeg.exe")):
            if candidate.is_file():
                return str(candidate)
    return None


class FFmpegMedia:
    """Extract audio or representative frames from a selected video/audio."""

    def __init__(
        self,
        command: str | None = None,
        *,
        timeout: float = 120.0,
        workdir: str | Path | None = None,
    ):
        self.command = command or find_ffmpeg()
        if not self.command:
            raise MediaError(
                "FFMPEG_MISSING",
                "ffmpeg was not found; install it or set FFMPEG_CMD",
            )
        if type(timeout) not in (int, float) or timeout <= 0:
            raise ValueError("timeout must be a positive number")
        self.timeout = float(timeout)
        self.workdir = Path(workdir) if workdir is not None else None

    @staticmethod
    def _validate(media: bytes) -> bytes:
        if not isinstance(media, (bytes, bytearray)) or not media:
            raise MediaError("INVALID_MEDIA", "media bytes are required")
        if len(media) > MAX_MEDIA_BYTES:
            raise MediaError("INVALID_MEDIA", "media is too large")
        return bytes(media)

    def _run(
        self, arguments: list[str], *, cwd: Path | None = None
    ) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                [self.command, *arguments],
                capture_output=True,
                timeout=self.timeout,
                check=False,
                cwd=str(cwd) if cwd is not None else None,
            )
        except subprocess.TimeoutExpired as exc:
            raise MediaError("MEDIA_TIMEOUT", "ffmpeg timed out") from exc

    def extract_audio(
        self,
        media: bytes,
        *,
        sample_rate: int = 16000,
        channels: int = 1,
    ) -> bytes:
        data = self._validate(media)
        if type(sample_rate) is not int or sample_rate <= 0:
            raise ValueError("sample_rate must be a positive integer")
        if type(channels) is not int or channels not in (1, 2):
            raise ValueError("channels must be 1 or 2")
        directory = self.workdir if self.workdir is not None else Path(tempfile.gettempdir())
        directory.mkdir(parents=True, exist_ok=True)
        prefix = "tushiji-media-" + uuid.uuid4().hex
        input_path = directory / (prefix + ".bin")
        try:
            input_path.write_bytes(data)
            completed = self._run(
                [
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    input_path.name,
                    "-vn",
                    "-ac",
                    str(channels),
                    "-ar",
                    str(sample_rate),
                    "-f",
                    "wav",
                    "pipe:1",
                ],
                cwd=directory,
            )
        finally:
            try:
                input_path.unlink()
            except OSError:
                pass
        if completed.returncode != 0 or not completed.stdout:
            raise MediaError("MEDIA_EXTRACT_FAILED", "ffmpeg could not extract audio")
        return completed.stdout

    def extract_frames(
        self,
        media: bytes,
        *,
        interval_seconds: float = 1.0,
        max_frames: int = 8,
    ) -> list[dict[str, Any]]:
        data = self._validate(media)
        if type(interval_seconds) not in (int, float) or interval_seconds <= 0:
            raise ValueError("interval_seconds must be a positive number")
        if type(max_frames) is not int or max_frames <= 0 or max_frames > 60:
            raise ValueError("max_frames must be between 1 and 60")
        prefix = "tushiji-frames-" + uuid.uuid4().hex
        directory = self.workdir if self.workdir is not None else Path(tempfile.gettempdir())
        directory.mkdir(parents=True, exist_ok=True)
        input_path = directory / (prefix + ".bin")
        glob_pattern = str(directory / (prefix + "-*.jpg"))
        try:
            input_path.write_bytes(data)
            completed = self._run(
                [
                    "-hide_banner",
                    "-loglevel",
                    "error",
                    "-i",
                    input_path.name,
                    "-vf",
                    f"fps=1/{float(interval_seconds):g}",
                    "-frames:v",
                    str(max_frames),
                    "-q:v",
                    "3",
                    prefix + "-%03d.jpg",
                ],
                cwd=directory,
            )
            if completed.returncode != 0:
                raise MediaError("MEDIA_EXTRACT_FAILED", "ffmpeg could not extract frames")
            frames: list[dict[str, Any]] = []
            for index, path in enumerate(sorted(glob.glob(glob_pattern))):
                frame_bytes = Path(path).read_bytes()
                if not frame_bytes:
                    continue
                frames.append(
                    {
                        "frameIndex": index,
                        "timeMs": int(round(index * float(interval_seconds) * 1000)),
                        "mime": "image/jpeg",
                        "image": frame_bytes,
                    }
                )
            return frames
        finally:
            try:
                input_path.unlink()
            except OSError:
                pass
            for path in glob.glob(glob_pattern):
                try:
                    os.unlink(path)
                except OSError:
                    pass
