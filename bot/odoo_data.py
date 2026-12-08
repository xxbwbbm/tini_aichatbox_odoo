"""
Read-only data access to Odoo (JSON-2 API for Odoo 19+, XML-RPC fallback).

Every public function returns plain Python dicts/lists so the same data can be
(1) formatted into Telegram messages and (2) handed to the AI as tool results.
No function here writes to Odoo.
"""

import os
import logging
import xmlrpc.client
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests

log = logging.getLogger("odoo-data")

ODOO_URL = os.environ["ODOO_URL"].rstrip("/")
ODOO_DB = os.environ["ODOO_DB"]
ODOO_LOGIN = os.environ["ODOO_LOGIN"]
ODOO_API_KEY = os.environ.get("ODOO_API_KEY", "")  # the web chat bot signs in with a password instead
TZ = ZoneInfo(os.environ.get("TIMEZONE", "Asia/Ho_Chi_Minh"))
DT_FMT = "%Y-%m-%d %H:%M:%S"


# ------------------------------------------------------------ client ---

class Odoo:
    def __init__(self):
        self.mode = None   # "json2" or "xmlrpc", detected on first call
        self.uid = None

    def _json2(self, model, method, payload):
        r = requests.post(
            f"{ODOO_URL}/json/2/{model}/{method}",
            json=payload,
            headers={"Authorization": f"bearer {ODOO_API_KEY}", "X-Odoo-Database": ODOO_DB},
            timeout=30,
        )
        if r.status_code == 404:
            raise NotImplementedError
        if r.status_code in (401, 403):
            raise RuntimeError(
                f"Odoo từ chối đăng nhập (HTTP {r.status_code}). Kiểm tra ODOO_URL (link hiện tại?), "
                f"ODOO_DB, ODOO_API_KEY trong .env. Chi tiết: {r.text[:200]}")
        r.raise_for_status()
        return r.json()

    def _xmlrpc(self, model, method, payload):
        if self.uid is None:
            common = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/common")
            self.uid = common.authenticate(ODOO_DB, ODOO_LOGIN, ODOO_API_KEY, {})
            if not self.uid:
                raise RuntimeError("Odoo login failed: check ODOO_LOGIN / ODOO_API_KEY")
        obj = xmlrpc.client.ServerProxy(f"{ODOO_URL}/xmlrpc/2/object", allow_none=True)
        domain = payload.pop("domain", [])
        return obj.execute_kw(ODOO_DB, self.uid, ODOO_API_KEY, model, method, [domain], payload)

    def search_read(self, model, domain, fields, order=None, limit=None):
        payload = {"domain": domain, "fields": fields}
        if order:
            payload["order"] = order
        if limit:
            payload["limit"] = limit
        if self.mode in (None, "json2"):
            try:
                res = self._json2(model, "search_read", dict(payload))
                self.mode = "json2"
                return res
            except NotImplementedError:
                log.info("JSON-2 not available, using XML-RPC")
                self.mode = "xmlrpc"
        return self._xmlrpc(model, "search_read", dict(payload))


odoo = Odoo()


# ----------------------------------------------------------- helpers ---

def today():
    return datetime.now(TZ).date()


def parse_day(value, default):
    if not value:
        return default
    return value if isinstance(value, date) else date.fromisoformat(str(value)[:10])


def utc_bounds(day_from, day_to):
    """Local [day_from 00:00, day_to+1 00:00) -> UTC strings (Odoo stores UTC)."""
    start = datetime.combine(day_from, datetime.min.time(), TZ).astimezone(timezone.utc)
    end = datetime.combine(day_to + timedelta(days=1), datetime.min.time(), TZ).astimezone(timezone.utc)
    return start.strftime(DT_FMT), end.strftime(DT_FMT)


def to_local_date(dt_str):
    return datetime.strptime(dt_str, DT_FMT).replace(tzinfo=timezone.utc).astimezone(TZ).date()


# ------------------------------------------------------------ data API ---

def expiring_lots(days=3):
    """Lots with stock > 0 that are expired or expire within `days` days."""
    days = int(days)
    t = today()
    limit_utc = utc_bounds(t, t + timedelta(days=days))[1]
    lots = odoo.search_read(
        "stock.lot",
        [["expiration_date", "!=", False], ["expiration_date", "<", limit_utc], ["product_qty", ">", 0]],
        ["name", "product_id", "expiration_date", "product_qty"],
        order="expiration_date asc",
    )
    result = []
    for lot in lots:
        exp = to_local_date(lot["expiration_date"])
        result.append({
            "product": lot["product_id"][1],
            "lot": lot["name"],
            "qty": lot["product_qty"],
            "expiration_date": exp.isoformat(),
            "days_left": (exp - t).days,   # negative = already expired
        })
    return {"today": t.isoformat(), "window_days": days, "lots": result}


def cashflow(date_from=None, date_to=None):
    """Income (POS + customer invoices not from POS) and expenses (vendor bills)."""
    d_to = parse_day(date_to, today())
    d_from = parse_day(date_from, d_to)
    start, end = utc_bounds(d_from, d_to)

    pos = odoo.search_read(
        "pos.order",
        [["state", "in", ["paid", "done"]], ["date_order", ">=", start], ["date_order", "<", end]],
        ["amount_total"],
    )
    out_moves = odoo.search_read(
        "account.move",
        [["move_type", "in", ["out_invoice", "out_refund"]], ["state", "=", "posted"],
         ["invoice_date", ">=", d_from.isoformat()], ["invoice_date", "<=", d_to.isoformat()],
         ["pos_order_ids", "=", False]],  # POS invoices are already counted in POS
        ["amount_total_signed"],
    )
    in_moves = odoo.search_read(
        "account.move",
        [["move_type", "in", ["in_invoice", "in_refund"]], ["state", "=", "posted"],
         ["invoice_date", ">=", d_from.isoformat()], ["invoice_date", "<=", d_to.isoformat()]],
        ["amount_total_signed"],
    )
    pos_total = sum(o["amount_total"] for o in pos)
    inv_total = sum(m["amount_total_signed"] for m in out_moves)
    expense = -sum(m["amount_total_signed"] for m in in_moves)  # bills are negative when signed
    return {
        "date_from": d_from.isoformat(), "date_to": d_to.isoformat(), "currency": "VND",
        "income_pos": pos_total, "pos_orders": len(pos),
        "income_invoices": inv_total, "customer_invoices": len(out_moves),
        "expense_vendor_bills": expense, "vendor_bills": len(in_moves),
        "net": pos_total + inv_total - expense,
    }


def top_products(date_from=None, date_to=None, limit=5):
    """Best sellers by revenue, combining POS lines and confirmed sale order lines."""
    d_to = parse_day(date_to, today())
    d_from = parse_day(date_from, d_to - timedelta(days=6))
    start, end = utc_bounds(d_from, d_to)
    agg = {}

    for line in odoo.search_read(
        "pos.order.line",
        [["order_id.state", "in", ["paid", "done"]],
         ["order_id.date_order", ">=", start], ["order_id.date_order", "<", end]],
        ["product_id", "qty", "price_subtotal_incl"],
    ):
        a = agg.setdefault(line["product_id"][1], {"qty": 0, "revenue": 0})
        a["qty"] += line["qty"]
        a["revenue"] += line["price_subtotal_incl"]

    for line in odoo.search_read(
        "sale.order.line",
        [["order_id.state", "=", "sale"], ["display_type", "=", False],
         ["order_id.date_order", ">=", start], ["order_id.date_order", "<", end]],
        ["product_id", "product_uom_qty", "price_total"],
    ):
        if not line["product_id"]:
            continue
        a = agg.setdefault(line["product_id"][1], {"qty": 0, "revenue": 0})
        a["qty"] += line["product_uom_qty"]
        a["revenue"] += line["price_total"]

    ranked = sorted(agg.items(), key=lambda kv: kv[1]["revenue"], reverse=True)[: int(limit)]
    return {
        "date_from": d_from.isoformat(), "date_to": d_to.isoformat(), "currency": "VND",
        "products": [{"product": k, **v} for k, v in ranked],
    }


def stock_levels(keyword=None, max_qty=None, limit=20):
    """On-hand stock of tracked products, filtered by name keyword and/or max quantity."""
    domain = [["is_storable", "=", True]]
    if keyword:
        domain.append(["name", "ilike", keyword])
    if max_qty is not None:
        domain.append(["qty_available", "<=", float(max_qty)])
    rows = odoo.search_read("product.product", domain,
                            ["display_name", "qty_available", "uom_id"], limit=int(limit))
    return {"products": [{"product": r["display_name"], "qty": r["qty_available"],
                          "uom": r["uom_id"][1] if r["uom_id"] else ""} for r in rows]}
