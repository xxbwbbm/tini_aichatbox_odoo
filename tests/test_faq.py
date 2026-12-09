"""Offline tests for the fixed answers of the website chat. Run: python -m unittest discover -s tests -v"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bot"))
import faq  # noqa: E402

CATALOG = [
    {"name": "Bánh kem Tiramisu", "prices": [290000, 340000, 390000], "qty": 27},
    {"name": "Bánh kem Vani", "prices": [320000, 370000, 420000], "qty": 0},
    {"name": "Croissant", "prices": [25000], "qty": 8},
    {"name": "Su kem", "prices": [12000], "qty": 10},
    {"name": "Muffin việt quất", "prices": [20000], "qty": 10},
    {"name": "Gato cuộn dâu", "prices": [150000], "qty": 30},
]


class FaqTest(unittest.TestCase):
    def test_hours_with_and_without_accents(self):
        for q in ["Mấy giờ đóng cửa vậy shop?", "may gio mo cua", "Tiệm mở cửa lúc mấy giờ ạ"]:
            self.assertIn("7:30 – 21:00", faq.answer(q, CATALOG), q)

    def test_contact(self):
        self.assertIn("028 3722 5986", faq.answer("cho mình xin số điện thoại", CATALOG))
        self.assertIn("Võ Văn Ngân", faq.answer("tiem o dau", CATALOG))

    def test_price_and_stock(self):
        a = faq.answer("tiramisu con khong, gia bao nhieu?", CATALOG)
        self.assertIn("290.000đ – 390.000đ", a)
        self.assertIn("còn 27 cái", a)
        self.assertEqual(faq.answer("Giá croissant?", CATALOG), "• Croissant: 25.000đ")
        self.assertIn("đang hết hàng", faq.answer("bánh kem vani còn hàng không", CATALOG))

    def test_suggest_with_budget(self):
        a = faq.answer("gợi ý bánh dưới 30k", CATALOG)
        self.assertIn("Su kem", a)
        self.assertNotIn("Tiramisu", a)
        self.assertNotIn("Vani", faq.answer("gợi ý món", CATALOG))  # out of stock is never suggested

    def test_other_questions_go_to_ai(self):
        for q in ["bánh nào hợp tặng sinh nhật mẹ?", "mấy giờ đóng cửa, có giao hàng không?",
                  "bánh có trứng không", "giá bao nhiêu", "tiramisu"]:
            self.assertIsNone(faq.answer(q, CATALOG), q)

    def test_address_word_dau_is_not_strawberry(self):
        self.assertNotIn("Gato", faq.answer("tiệm ở đâu vậy", CATALOG))


if __name__ == "__main__":
    unittest.main()
