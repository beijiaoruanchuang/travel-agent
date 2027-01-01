import json
import unittest

from memory.inference import (
    InferenceError,
    SiliconFlowClient,
    image_bytes_to_data_url,
    parse_json_response,
)


class FakeTransport:
    def __init__(self, status=200, body=None):
        self.status = status
        self.body = body if body is not None else {
            "choices": [{"message": {"content": '{"proposals": []}'}}]
        }
        self.calls = []

    def __call__(self, method, url, headers, body, timeout):
        self.calls.append(
            {"method": method, "url": url, "headers": dict(headers),
             "body": body, "timeout": timeout}
        )
        return self.status, {}, json.dumps(self.body).encode("utf-8")


class InferenceTests(unittest.TestCase):
    def test_missing_key_fails_closed(self):
        with self.assertRaises(InferenceError) as raised:
            SiliconFlowClient(api_key="", transport=FakeTransport())
        self.assertEqual(raised.exception.code, "MISSING_API_KEY")

    def test_cloud_call_requires_explicit_authorization(self):
        transport = FakeTransport()
        client = SiliconFlowClient(api_key="test-key", transport=transport)
        with self.assertRaises(InferenceError) as raised:
            client.chat([{"role": "user", "content": "hi"}])
        self.assertEqual(raised.exception.code, "CLOUD_NOT_AUTHORIZED")
        self.assertEqual(transport.calls, [])

    def test_chat_and_image_request_shape(self):
        transport = FakeTransport()
        client = SiliconFlowClient(
            api_key="test-key", transport=transport, model="test-model"
        )
        result = client.analyze_images(
            "提取地点候选",
            ["data:image/png;base64,AAAA", "https://example.invalid/a.jpg"],
            allow_cloud=True,
            system="只按资料提取候选",
        )
        self.assertEqual(result, {"proposals": []})
        self.assertEqual(len(transport.calls), 1)
        call = transport.calls[0]
        self.assertEqual(call["method"], "POST")
        self.assertTrue(call["url"].endswith("/chat/completions"))
        self.assertEqual(call["headers"]["Authorization"], "Bearer test-key")
        body = json.loads(call["body"].decode("utf-8"))
        self.assertEqual(body["model"], "test-model")
        self.assertEqual(body["stream"], False)
        self.assertEqual(body["response_format"], {"type": "json_object"})
        messages = body["messages"]
        self.assertEqual(messages[0]["role"], "system")
        content = messages[1]["content"]
        self.assertEqual(content[0], {"type": "text", "text": "提取地点候选"})
        self.assertEqual(content[1]["type"], "image_url")
        self.assertEqual(content[1]["image_url"]["url"], "data:image/png;base64,AAAA")
        self.assertNotIn("test-key", repr(client))

    def test_local_image_path_and_bad_refs_are_rejected(self):
        transport = FakeTransport()
        client = SiliconFlowClient(api_key="test-key", transport=transport)
        with self.assertRaises(InferenceError) as raised:
            client.analyze_images("x", ["/private/photo.jpg"], allow_cloud=True)
        self.assertEqual(raised.exception.code, "UNSUPPORTED_IMAGE_REF")
        self.assertEqual(transport.calls, [])
        with self.assertRaises(InferenceError) as raised:
            client.analyze_images("x", ["data:image/png;base64,"], allow_cloud=True)
        self.assertEqual(raised.exception.code, "INVALID_IMAGE")
        with self.assertRaises(InferenceError) as raised:
            client.analyze_images("x", [], allow_cloud=True)
        self.assertEqual(raised.exception.code, "INVALID_REQUEST")

    def test_http_error_does_not_echo_key_or_body(self):
        transport = FakeTransport(status=429, body={"error": "limit"})
        client = SiliconFlowClient(api_key="secret-key", transport=transport)
        with self.assertRaises(InferenceError) as raised:
            client.chat([{"role": "user", "content": "hi"}], allow_cloud=True)
        self.assertEqual(raised.exception.code, "HTTP_ERROR")
        self.assertNotIn("secret-key", str(raised.exception))
        self.assertEqual(raised.exception.details, {"status": 429})

    def test_json_parsing_tolerates_fences_and_rejects_bad_output(self):
        self.assertEqual(
            parse_json_response('```json\n{"proposals": [{"place": "湖边书屋"}]}\n```'),
            {"proposals": [{"place": "湖边书屋"}]},
        )
        with self.assertRaises(InferenceError) as raised:
            parse_json_response("不是 JSON")
        self.assertEqual(raised.exception.code, "MODEL_FORMAT")

    def test_transcribe_multipart_and_response(self):
        transport = FakeTransport(body={"text": "我喜欢窗边的光"})
        client = SiliconFlowClient(api_key="test-key", transport=transport)
        result = client.transcribe(b"fake-audio", filename="voice.m4a", allow_cloud=True)
        self.assertEqual(result["text"], "我喜欢窗边的光")
        call = transport.calls[0]
        self.assertTrue(call["url"].endswith("/audio/transcriptions"))
        self.assertIn("multipart/form-data; boundary=", call["headers"]["Content-Type"])
        body = call["body"]
        self.assertIn(b'name="model"', body)
        self.assertIn(b"FunAudioLLM/SenseVoiceSmall", body)
        self.assertIn(b'name="language"', body)
        self.assertIn(b'filename="voice.m4a"', body)
        self.assertIn(b"fake-audio", body)
        with self.assertRaises(InferenceError) as raised:
            client.transcribe(b"fake-audio", allow_cloud=False)
        self.assertEqual(raised.exception.code, "CLOUD_NOT_AUTHORIZED")

    def test_image_data_url_encoding(self):
        value = image_bytes_to_data_url(b"abc", "image/png")
        self.assertEqual(value, "data:image/png;base64,YWJj")
        with self.assertRaises(InferenceError):
            image_bytes_to_data_url(b"", "image/png")
        with self.assertRaises(InferenceError):
            image_bytes_to_data_url(b"abc", "text/plain")


if __name__ == "__main__":
    unittest.main()
