"""Offline tests for the website chat answer order: fixed answer, then AI, then fallback."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bot"))
for k, v in {"ODOO_URL": "http://odoo.test", "ODOO_DB": "db", "ODOO_LOGIN": "u",
             "AI_API_KEY": "test-key", "AI_MODEL": "m1"}.items():
    os.environ.setdefault(k, v)
import web_chat  # noqa: E402

CATALOG = [{"name": "Croissant", "prices": [25000], "qty": 8}]


class ReplyTest(unittest.TestCase):
    def test_fixed_answer_does_not_call_ai(self):
        with mock.patch.object(web_chat, "ask_ai") as ai:
            self.assertIn("25.000đ", web_chat.reply("giá croissant", CATALOG, [0]))
        ai.assert_not_called()

    def test_ai_then_fallback_and_limit(self):
        used = [0]
        with mock.patch.object(web_chat, "ask_ai", return_value="Có ạ"):
            self.assertEqual(web_chat.reply("bánh nào hợp tặng mẹ?", CATALOG, used), "Có ạ")
        with mock.patch.object(web_chat, "ask_ai", side_effect=RuntimeError("down")):
            self.assertEqual(web_chat.reply("bánh nào hợp tặng mẹ?", CATALOG, used), web_chat.FALLBACK)
        used[0] = web_chat.MAX_AI_PER_CHAT
        with mock.patch.object(web_chat, "ask_ai") as ai:
            self.assertEqual(web_chat.reply("bánh nào hợp tặng mẹ?", CATALOG, used), web_chat.FALLBACK)
        ai.assert_not_called()

    def test_plain_strips_html(self):
        self.assertEqual(web_chat.plain("<p>gi&aacute; <b>bao</b> nhi&ecirc;u</p>"), "giá  bao  nhiêu")


if __name__ == "__main__":
    unittest.main()
