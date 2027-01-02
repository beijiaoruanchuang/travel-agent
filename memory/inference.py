"""B · Optional SiliconFlow inference adapters (text, image and audio).

This module is an adapter seam only: it contains no API key, makes no request
unless the caller explicitly passes ``allow_cloud=True``, and never reads
local files on its own.  The host must first show the user which text/images
will be sent and obtain authorization; only already-selected data URLs may be
submitted.  Model output is a proposal, never a direct memory write.

The HTTP transport is injectable so offline tests can verify request shape,
authorization and error handling without network access.  API reference:
https://docs.siliconflow.cn/docs/api/audio-transcriptions-post and the
documented chat-completions image_url format.
"""

from __future__ import annotations

import base64
import json
import os
import secrets
import urllib.error
import urllib.request
from typing import Any, Callable, Mapping

DEFAULT_BASE_URL = "https://api.siliconflow.cn/v1"
DEFAULT_MODEL = "zai-org/GLM-5.3-Flash"
DEFAULT_AUDIO_MODEL = "FunAudioLLM/SenseVoiceSmall"
MAX_IMAGE_REF_CHARS = 16 * 1024 * 1024
MAX_AUDIO_BYTES = 32 * 1024 * 1024

Transport = Callable[[str, str, dict[str, str], bytes | None, float], tuple[int, dict[str, str], bytes]]


class InferenceError(Exception):
    """Stable error for the optional inference adapter."""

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


def _urllib_transport(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
    timeout: float,
) -> tuple[int, dict[str, str], bytes]:
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, dict(response.headers), response.read()
    except urllib.error.HTTPError as error:
        try:
            payload = error.read()
        except OSError:
            payload = b""
        return error.code, dict(error.headers or {}), payload
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise InferenceError("NETWORK_ERROR", f"model request failed: {error}") from error


def parse_json_response(text: str) -> Any:
    """Parse a JSON object/array from a model response, tolerating fences."""
    if not isinstance(text, str) or not text.strip():
        raise InferenceError("MODEL_FORMAT", "model returned an empty response")
    value = text.strip()
    if value.startswith("```"):
        lines = value.splitlines()
        if len(lines) >= 2 and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        value = "\n".join(lines).strip()
    try:
        parsed = json.loads(value)
    except ValueError as exc:
        raise InferenceError("MODEL_FORMAT", "model response is not valid JSON") from exc
    if not isinstance(parsed, (dict, list)):
        raise InferenceError("MODEL_FORMAT", "model response must be a JSON object or array")
    return parsed


def _check_image_ref(image: str) -> None:
    if not isinstance(image, str) or not image.strip():
        raise InferenceError("INVALID_IMAGE", "image reference must be non-empty")
    if len(image) > MAX_IMAGE_REF_CHARS:
        raise InferenceError("INVALID_IMAGE", "image reference is too large")
    value = image.strip()
    if value.startswith("data:image/") and ";base64," in value:
        if value.split(";base64,", 1)[1].strip():
            return
        raise InferenceError("INVALID_IMAGE", "image data URL is empty")
    if value.startswith("https://"):
        return
    # Local paths and arbitrary URI schemes are rejected: the adapter must
    # not read files the host did not explicitly select and encode.
    raise InferenceError(
        "UNSUPPORTED_IMAGE_REF",
        "image reference must be a data:image/...;base64 URL or an https URL",
    )


class SiliconFlowClient:
    """Minimal SiliconFlow chat/vision/transcription client."""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        model: str | None = None,
        audio_model: str | None = None,
        timeout: float = 60.0,
        transport: Transport | None = None,
    ):
        key = api_key if api_key is not None else os.environ.get("SILICONFLOW_API_KEY")
        if not isinstance(key, str) or not key.strip():
            raise InferenceError("MISSING_API_KEY", "SILICONFLOW_API_KEY is not configured")
        self._api_key = key.strip()
        self.base_url = (base_url or os.environ.get("SILICONFLOW_BASE_URL")
                         or DEFAULT_BASE_URL).rstrip("/")
        self.model = model or os.environ.get("SILICONFLOW_MODEL") or DEFAULT_MODEL
        self.audio_model = (audio_model or os.environ.get("SILICONFLOW_AUDIO_MODEL")
                            or DEFAULT_AUDIO_MODEL)
        if type(timeout) not in (int, float) or timeout <= 0:
            raise ValueError("timeout must be a positive number")
        self.timeout = float(timeout)
        self._transport = transport or _urllib_transport

    def __repr__(self) -> str:  # never expose the key in logs
        return f"SiliconFlowClient(base_url={self.base_url!r}, model={self.model!r})"

    def _post_json(self, path: str, payload: Mapping[str, Any], allow_cloud: bool) -> Any:
        if allow_cloud is not True:
            raise InferenceError(
                "CLOUD_NOT_AUTHORIZED",
                "explicit allow_cloud=True is required after showing the user the payload",
            )
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Authorization": "Bearer " + self._api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        status, _headers, raw = self._transport(
            "POST", f"{self.base_url}{path}", headers, body, self.timeout
        )
        if status < 200 or status >= 300:
            raise InferenceError(
                "HTTP_ERROR",
                f"model request failed with HTTP {status}",
                {"status": status},
            )
        try:
            return json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise InferenceError("MODEL_FORMAT", "inference response is not JSON") from exc

    def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        allow_cloud: bool = False,
        temperature: float = 0.1,
        max_tokens: int = 1024,
        response_format: Mapping[str, Any] | None = None,
    ) -> str:
        if not isinstance(messages, list) or not messages:
            raise InferenceError("INVALID_REQUEST", "messages must be a non-empty list")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if response_format is not None:
            payload["response_format"] = dict(response_format)
        data = self._post_json("/chat/completions", payload, allow_cloud)
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise InferenceError("MODEL_FORMAT", "unexpected chat response shape") from exc
        if not isinstance(content, str):
            raise InferenceError("MODEL_FORMAT", "chat content must be text")
        return content

    def analyze_images(
        self,
        prompt: str,
        images: list[str],
        *,
        allow_cloud: bool = False,
        system: str | None = None,
        temperature: float = 0.1,
        max_tokens: int = 1024,
    ) -> Any:
        """Send only explicitly selected image data URLs/HTTPS references."""
        if not isinstance(prompt, str) or not prompt.strip():
            raise InferenceError("INVALID_REQUEST", "prompt is required")
        if not isinstance(images, list) or not images:
            raise InferenceError("INVALID_REQUEST", "images must be a non-empty list")
        for image in images:
            _check_image_ref(image)
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        content.extend(
            {"type": "image_url", "image_url": {"url": image.strip()}}
            for image in images
        )
        messages: list[dict[str, Any]] = []
        if system:
            messages.append({"role": "system", "content": system})
        messages.append({"role": "user", "content": content})
        return parse_json_response(
            self.chat(
                messages,
                allow_cloud=allow_cloud,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format={"type": "json_object"},
            )
        )

    def transcribe(
        self,
        audio: bytes,
        *,
        filename: str = "audio.m4a",
        language: str = "zh",
        allow_cloud: bool = False,
    ) -> dict[str, Any]:
        """Transcribe explicitly selected audio bytes with the configured model."""
        if allow_cloud is not True:
            raise InferenceError(
                "CLOUD_NOT_AUTHORIZED",
                "explicit allow_cloud=True is required after showing the user the audio",
            )
        if not isinstance(audio, (bytes, bytearray)) or not audio:
            raise InferenceError("INVALID_AUDIO", "audio bytes are required")
        if len(audio) > MAX_AUDIO_BYTES:
            raise InferenceError("INVALID_AUDIO", "audio is too large")
        if not isinstance(filename, str) or not filename or "/" in filename or "\\" in filename:
            raise InferenceError("INVALID_REQUEST", "filename must be a plain name")
        boundary = "----tushiji" + secrets.token_hex(12)
        parts: list[bytes] = []

        def field(name: str, value: str) -> None:
            parts.append(
                f"--{boundary}\r\nContent-Disposition: form-data; name=\"{name}\"\r\n\r\n{value}\r\n".encode(
                    "utf-8"
                )
            )

        field("model", self.audio_model)
        if language:
            field("language", language)
        field("response_format", "json")
        parts.append(
            (
                f"--{boundary}\r\n"
                f"Content-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
                "Content-Type: application/octet-stream\r\n\r\n"
            ).encode("utf-8")
        )
        parts.append(bytes(audio))
        parts.append(f"\r\n--{boundary}--\r\n".encode("utf-8"))
        body = b"".join(parts)
        headers = {
            "Authorization": "Bearer " + self._api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
            "Accept": "application/json",
        }
        status, _headers, raw = self._transport(
            "POST", f"{self.base_url}/audio/transcriptions", headers, body, self.timeout
        )
        if status < 200 or status >= 300:
            raise InferenceError(
                "HTTP_ERROR", f"transcription failed with HTTP {status}", {"status": status}
            )
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            raise InferenceError("MODEL_FORMAT", "transcription response is not JSON") from exc
        if not isinstance(data, dict) or not isinstance(data.get("text"), str):
            raise InferenceError("MODEL_FORMAT", "transcription response has no text")
        return data


def image_bytes_to_data_url(data: bytes, mime: str = "image/jpeg") -> str:
    """Encode an already-selected image for the explicit cloud request."""
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise InferenceError("INVALID_IMAGE", "image bytes are required")
    if not isinstance(mime, str) or not mime.startswith("image/"):
        raise InferenceError("INVALID_IMAGE", "mime must be an image type")
    return f"data:{mime};base64," + base64.b64encode(bytes(data)).decode("ascii")
