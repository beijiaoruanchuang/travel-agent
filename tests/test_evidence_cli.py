import argparse
import json
import unittest
from unittest.mock import patch

from routes.compare_opinions import compare
from routes.evidence_cli import DEFAULT_MODEL, configure
from routes.opinions import interpret, siliconflow


class EvidenceProviderTests(unittest.TestCase):
    @patch("routes.opinions.request")
    @patch("routes.evidence_cli.key", side_effect=lambda name: name)
    def test_split_credentials(self, key, request):
        args = argparse.Namespace(provider="siliconflow", model=None, web=True)
        search, model = configure(None, args)
        self.assertEqual(search, "QIANFAN_API_KEY")
        request.return_value = json.dumps({"choices": [{"message": {"content": '{"claims":[]}'}}]})
        model("店", [])
        host, path, body, token = request.call_args.args
        self.assertEqual((host, path, token), ("api.siliconflow.cn", "/v1/chat/completions",
                                               "SILICONFLOW_API_KEY"))
        self.assertEqual(json.loads(body)["model"], DEFAULT_MODEL)
        self.assertEqual(json.loads(body)["response_format"]["type"], "json_object")

    @patch("routes.opinions.request")
    @patch("routes.evidence_cli.key", return_value="")
    def test_missing_key_no_fallback(self, key, request):
        args = argparse.Namespace(provider=None, model=None, public=None)
        search, model = configure(None, args, check=True)
        self.assertIsNone(search)
        key.assert_called_once_with("SILICONFLOW_API_KEY")
        self.assertEqual(interpret("店", [{"text": "今天没有排队"}], model)["reason"],
                         "missing_model_config")
        request.assert_not_called()

    @patch("routes.evidence_cli.key", return_value="search")
    def test_search_alone(self, key):
        args = argparse.Namespace(provider=None, model=None, web=True)
        self.assertEqual(configure(None, args), ("search", None))
        args.model = "ernie"
        self.assertEqual(configure(None, args)[1].func.__name__, "qianfan")

    def test_wrong_branch_index_rejected(self):
        def mismatch(place, docs):
            return dict(claims=[dict(id=0, topic="seats", stance="negative",
                                     quote=docs[1]["text"], when="午后")])
        result = compare(mismatch)[1]
        self.assertEqual(result["rejected"], 1)
        self.assertEqual(result["status"], "no_grounded_claim")

    @patch("routes.opinions.request")
    def test_truncated_response(self, request):
        request.return_value = '{"choices":[{"finish_reason":"length"}]}'
        result = interpret("店", [{"text": "今天没有排队"}],
                           lambda p, d: siliconflow("test", DEFAULT_MODEL, p, d))
        self.assertEqual(result["reason"], "incomplete_generation")
