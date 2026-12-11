import os
import sys
import unittest

os.environ.setdefault("TELEGRAM_BOT_TOKEN", "test-token")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bot"))

import bot  # noqa: E402


def lot(product, n, days_left, qty=2.0):
    return {"product": product, "lot": f"L{n}", "qty": qty,
            "expiration_date": "2026-11-27", "days_left": days_left}


class ExpiryAlertTest(unittest.TestCase):
    def test_empty(self):
        self.assertIn("Không có lô", bot.fmt_expiry({"lots": [], "window_days": 3}))

    def test_few_lots_listed_one_by_one(self):
        text = bot.fmt_expiry({"lots": [lot("Bánh A", 1, -2), lot("Bánh B", 2, 1)], "window_days": 3})
        self.assertIn("Lô L1", text)
        self.assertIn("Đã hết hạn (1 lô)", text)
        self.assertIn("Sắp hết hạn trong 3 ngày (1 lô)", text)

    def test_many_lots_grouped_by_product(self):
        lots = [lot("Bánh A", i, -14) for i in range(30)] + [lot("Bánh B", 100 + i, -10) for i in range(19)]
        text = bot.fmt_expiry({"lots": lots, "window_days": 3})
        self.assertIn("Đã hết hạn (49 lô)", text)
        self.assertIn("• Bánh A: 30 lô · SL 60", text)
        self.assertNotIn("Lô L1 ", text)
        self.assertLess(len(text), 4000)

    def test_split_keeps_lines_whole(self):
        text = "\n".join(f"<b>dòng {i}</b> " + "x" * 50 for i in range(200))
        chunks = bot.split_message(text, limit=1000)
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            self.assertLessEqual(len(c), 1000)
            self.assertEqual(c.count("<b>"), c.count("</b>"))
        self.assertEqual("\n".join(chunks), text)


if __name__ == "__main__":
    unittest.main()
