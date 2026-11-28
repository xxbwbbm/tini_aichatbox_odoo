"""Offline tests for the Responses API adapter (no network, no Odoo).

Run: python -m unittest discover -s tests -v
"""
import importlib
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bot"))
for k, v in {"ODOO_URL": "http://odoo.test", "ODOO_DB": "db", "ODOO_LOGIN": "u",
             "ODOO_API_KEY": "k", "AI_API_KEY": "test-key",
             "AI_BASE_URL": "https://relay.test/v1", "AI_MODEL": "m1"}.items():
    os.environ.setdefault(k, v)


def load(style):
    os.environ["AI_API_STYLE"] = style
    import ai_agent
    return importlib.reload(ai_agent)


class FakeResp:
    def __init__(self, data, status=200):
        self.status_code, self._data, self.text = status, data, json.dumps(data)

    def json(self):
        return self._data


class ResponsesAdapterTest(unittest.TestCase):
    def test_tools_and_body_conversion(self):
        ai = load("responses")
        msgs = [{"role": "system", "content": "SYS"},
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "c1", "type": "function",
                     "function": {"name": "cashflow", "arguments": "{}"}}]},
                {"role": "tool", "tool_call_id": "c1", "content": "{\"in\": 1}"}]
        body = ai._responses_body("m1", msgs, ai.TOOLS)
        self.assertEqual(body["instructions"], "SYS")
        self.assertNotIn("temperature", body)
        self.assertEqual(body["input"][0], {"role": "user", "content": "hi"})
        self.assertEqual(body["input"][1]["type"], "function_call")
        self.assertNotIn("id", body["input"][1])
        self.assertEqual(body["input"][2], {"type": "function_call_output",
                                            "call_id": "c1", "output": "{\"in\": 1}"})
        self.assertEqual(body["tools"][0]["name"], "expiring_lots")
        self.assertNotIn("function", body["tools"][0])

    def test_ask_full_tool_round(self):
        ai = load("responses")
        replies = [
            FakeResp({"output": [
                {"type": "reasoning", "id": "rs_1", "summary": []},
                {"type": "function_call", "id": "fc_1", "call_id": "call_1",
                 "name": "cashflow", "arguments": "{\"date_from\": \"2026-11-28\"}"}]}),
            FakeResp({"output": [{"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": "Thu hôm nay: <b>100.000đ</b>"}]}]}),
        ]
        with mock.patch.object(ai.requests, "post", side_effect=replies) as post, \
             mock.patch.dict(ai.TOOL_FUNCS, {"cashflow": lambda **kw: {"income": 100000, "args": kw}}):
            answer = ai.ask(1, "thu hôm nay?")
        self.assertEqual(answer, "Thu hôm nay: <b>100.000đ</b>")
        self.assertTrue(post.call_args_list[0].args[0].endswith("/responses"))
        second = post.call_args_list[1].kwargs["json"]["input"]
        out = [i for i in second if i.get("type") == "function_call_output"][0]
        self.assertEqual(out["call_id"], "call_1")
        self.assertIn("100000", out["output"])

    def test_chat_style_unchanged(self):
        ai = load("chat")
        reply = FakeResp({"choices": [{"message": {"role": "assistant", "content": "OK"}}]})
        with mock.patch.object(ai.requests, "post", return_value=reply) as post:
            self.assertEqual(ai.ask(2, "hi"), "OK")
        self.assertTrue(post.call_args.args[0].endswith("/chat/completions"))
        self.assertEqual(post.call_args.kwargs["json"]["temperature"], 0.3)


if __name__ == "__main__":
    unittest.main()
