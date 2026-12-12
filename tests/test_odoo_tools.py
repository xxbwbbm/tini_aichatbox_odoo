"""Offline tests for the order / refund / menu / customer tools (fake Odoo, no network).

Run: python -m unittest discover -s tests -v
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "bot"))
for k, v in {"ODOO_URL": "http://odoo.test", "ODOO_DB": "db", "ODOO_LOGIN": "u",
             "ODOO_API_KEY": "k", "AI_API_KEY": "test-key", "AI_MODEL": "m1"}.items():
    os.environ.setdefault(k, v)

import odoo_data as od  # noqa: E402

FIELDS = {
    "sale.order": {"name", "state", "partner_id", "date_order", "amount_total", "invoice_status",
                   "delivery_status", "source_id", "client_order_ref"},
    "crm.lead": {"name", "partner_id", "stage_id", "user_id", "create_date",
                 "date_last_stage_update", "description", "team_id"},
    "crm.team": {"name"},
    "pos.order": {"name", "state", "partner_id", "date_order", "amount_total", "pos_reference",
                  "session_id", "refunded_order_id"},
    "sale.order.line": {"product_id", "product_uom_qty", "qty_delivered", "price_total", "display_type"},
    "pos.order.line": {"product_id", "qty", "price_subtotal_incl"},
    "account.move": {"name", "state", "partner_id", "invoice_date", "amount_total", "payment_state",
                     "reversed_entry_id", "move_type"},
    "account.move.line": {"product_id", "quantity", "price_total", "display_type"},
    "stock.picking": {"name", "state", "partner_id", "scheduled_date", "return_id"},
    "product.template": {"name", "list_price", "available_in_pos", "is_published", "categ_id",
                         "public_categ_ids", "pos_categ_ids", "qty_available", "is_storable", "sale_ok"},
    "res.partner": {"name", "phone", "email", "category_id"},
    "loyalty.card": {"partner_id", "points", "program_id"},
}
INSTALLED = set(FIELDS) | {"pos.category", "product.public.category", "res.partner.category"}

DATA = {
    "sale.order": [{"id": 1, "name": "S00012", "state": "sale", "partner_id": [7, "Lan"],
                    "date_order": "2026-12-05 03:00:00", "amount_total": 150000,
                    "invoice_status": "to invoice", "delivery_status": "pending",
                    "source_id": [3, "Zalo"], "client_order_ref": "ZL-1112-01"}],
    "crm.team": [{"id": 1, "name": "Sales"}, {"id": 4, "name": "Chăm sóc khách hàng"}],
    "crm.lead": [
        {"id": 2, "name": "Bánh kem bị móp", "partner_id": [7, "Lan"], "stage_id": [9, "Đang xử lý"],
         "user_id": [2, "Admin"], "create_date": "2026-11-27 05:00:00",
         "date_last_stage_update": "2026-11-27 06:00:00",
         "description": "<p>Khách báo bánh   móp, mã đơn S00015</p>"},
        {"id": 1, "name": "Giao trễ", "partner_id": False, "stage_id": [6, "Đã đóng"],
         "user_id": False, "create_date": "2026-11-27 04:00:00",
         "date_last_stage_update": False, "description": False}],
    "pos.order": [{"id": 2, "name": "Shop/0005", "state": "paid", "partner_id": False,
                   "date_order": "2026-12-05 02:00:00", "amount_total": -40000,
                   "pos_reference": "Order 0005", "session_id": [1, "POS/001"],
                   "refunded_order_id": [3, "Shop/0004"]}],
    "sale.order.line": [{"id": 10, "product_id": [5, "Croissant"], "product_uom_qty": 3,
                         "qty_delivered": 0, "price_total": 150000, "display_type": False},
                        {"id": 11, "product_id": False, "display_type": "line_note"}],
    "pos.order.line": [],
    "account.move": [{"id": 4, "name": "RINV/2026/00001", "state": "posted", "partner_id": [7, "Lan"],
                      "invoice_date": "2026-12-04", "amount_total": 50000, "payment_state": "paid",
                      "reversed_entry_id": [9, "INV/2026/00009"], "move_type": "out_refund"}],
    "account.move.line": [],
    "stock.picking": [{"id": 6, "name": "WH/IN/00003", "state": "done", "partner_id": [7, "Lan"],
                       "scheduled_date": "2026-12-04 08:00:00", "return_id": [5, "WH/OUT/00010"]}],
    "product.template": [
        {"id": 20, "name": "Croissant", "list_price": 25000, "available_in_pos": True,
         "is_published": True, "categ_id": [1, "All / Bánh"], "public_categ_ids": [30],
         "pos_categ_ids": [40], "qty_available": 12, "is_storable": True},
        {"id": 21, "name": "Bánh mì lạt", "list_price": 15000, "available_in_pos": True,
         "is_published": False, "categ_id": [1, "All / Bánh"], "public_categ_ids": [],
         "pos_categ_ids": [41], "qty_available": 0, "is_storable": True}],
    "pos.category": [{"id": 40, "display_name": "Bánh ngọt"}, {"id": 41, "display_name": "Bánh mì"}],
    "product.public.category": [{"id": 30, "display_name": "Bánh Pháp"}],
    "res.partner": [{"id": 7, "name": "Lan", "phone": "0901", "email": "lan@example.com",
                     "category_id": [2]}],
    "res.partner.category": [{"id": 2, "display_name": "Vàng"}],
    "loyalty.card": [{"partner_id": [7, "Lan"], "points": 21000, "program_id": [1, "Tích điểm"]}],
}


def fake_search_read(model, domain, fields, order=None, limit=None):
    if model == "ir.model":
        return [{"model": domain[0][2]}] if domain[0][2] in INSTALLED else []
    for f in fields:
        assert f in FIELDS.get(model, {"display_name", "partner_id", "amount_total", "date_order"}), \
            f"{model} has no field {f}"
    return [dict(r) for r in DATA.get(model, [])]


def fake_call(model, method, payload):
    assert method == "fields_get"
    return {f: {"type": "char"} for f in FIELDS[model]}


class ToolsTest(unittest.TestCase):
    def setUp(self):
        od._MODELS.clear()
        od._FIELDS.clear()
        p1 = mock.patch.object(od.odoo, "search_read", side_effect=fake_search_read)
        p2 = mock.patch.object(od.odoo, "call", side_effect=fake_call)
        self.sr = p1.start()
        p2.start()
        self.addCleanup(mock.patch.stopall)

    def test_list_orders_all(self):
        r = od.list_orders()
        kinds = {o["kind"] for o in r["orders"]}
        self.assertEqual(kinds, {"sale", "pos"})
        sale = next(o for o in r["orders"] if o["kind"] == "sale")
        self.assertEqual(sale["status"], "Đã xác nhận")
        self.assertEqual(sale["delivery_status"], "Chưa giao")
        self.assertEqual(sale["date"], "2026-12-05 10:00")          # UTC -> Asia/Ho_Chi_Minh
        self.assertIn("pos: Đã thanh toán", r["count_by_status"])

    def test_list_orders_skips_missing_module(self):
        r = od.list_orders(kind="purchase")
        self.assertEqual(r["orders"], [])
        self.assertIn("purchase: module chưa cài", r["skipped"])

    def test_order_detail_skips_note_lines(self):
        r = od.order_detail("S00012")
        sale = next(d for d in r["found"] if d["kind"] == "sale")
        self.assertEqual([l["product"] for l in sale["lines"]], ["Croissant"])
        self.assertEqual(sale["invoice_status"], "Chờ xuất hóa đơn")

    def test_refunds(self):
        r = od.refunds()
        self.assertEqual(r["pos_refunds"][0]["refund_of"], "Shop/0004")
        self.assertEqual(r["pos_refund_total"], -40000)
        self.assertEqual(r["credit_notes"][0]["refund_of"], "INV/2026/00009")
        self.assertEqual(r["credit_notes"][0]["payment"], "Đã thanh toán")
        self.assertEqual(r["stock_returns"][0]["return_of"], "WH/OUT/00010")

    def test_menu_categories_and_filter(self):
        r = od.menu(channel="pos")
        self.assertEqual(r["total_found"], 2)
        croissant = r["products"][0]
        self.assertEqual(croissant["pos_categories"], ["Bánh ngọt"])
        self.assertEqual(croissant["website_categories"], ["Bánh Pháp"])
        self.assertEqual(croissant["stock"], 12)
        only_bread = od.menu(category="bánh mì")
        self.assertEqual([p["product"] for p in only_bread["products"]], ["Bánh mì lạt"])
        domains = [c.args[1] for c in self.sr.call_args_list if c.args[0] == "product.template"]
        self.assertIn(["available_in_pos", "=", True], domains[0])

    def test_customer_info(self):
        r = od.customer_info("Lan")
        c = r["customers"][0]
        self.assertEqual(c["tags"], ["Vàng"])
        self.assertEqual(c["loyalty"][0]["points"], 21000)
        self.assertEqual(c["orders"], 1)          # the POS order has no customer -> ignored
        self.assertEqual(c["spent"], 150000)

    def test_tools_registered(self):
        import ai_agent
        names = {t["function"]["name"] for t in ai_agent.TOOLS}
        self.assertEqual(names, set(ai_agent.TOOL_FUNCS))
        for n in ("list_orders", "order_detail", "refunds", "menu", "customer_info"):
            self.assertIn(n, names)


    def test_order_detail_shows_channel_source(self):
        sale = next(d for d in od.order_detail("S00012")["found"] if d["kind"] == "sale")
        self.assertEqual(sale["source"], "Zalo")
        self.assertEqual(sale["customer_ref"], "ZL-1112-01")

    def test_complaints_open_only(self):
        r = od.complaints()
        self.assertEqual(r["team"], "Chăm sóc khách hàng")
        self.assertEqual(r["total"], 1)
        c = r["complaints"][0]
        self.assertEqual(c["stage"], "Đang xử lý")
        self.assertEqual(c["content"], "Khách báo bánh móp, mã đơn S00015")
        self.assertEqual(c["created"], "2026-11-27 12:00")
        domain = next(cl.args[1] for cl in self.sr.call_args_list if cl.args[0] == "crm.lead")
        self.assertEqual(domain[0], ["team_id", "in", [4]])

    def test_complaints_all_counts_stages(self):
        r = od.complaints(status="all")
        self.assertEqual(r["total"], 2)
        self.assertEqual(r["count_by_stage"], {"Đang xử lý": 1, "Đã đóng": 1})
        closed = next(c for c in r["complaints"] if c["id"] == 1)
        self.assertEqual(closed["customer"], "Chưa gắn khách")


if __name__ == "__main__":
    unittest.main()
