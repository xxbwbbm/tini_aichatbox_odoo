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

    def call(self, model, method, payload):
        """Call a model method with keyword args (JSON-2 first, XML-RPC fallback)."""
        if self.mode in (None, "json2"):
            try:
                res = self._json2(model, method, dict(payload))
                self.mode = "json2"
                return res
            except NotImplementedError:
                if self.mode == "json2":   # JSON-2 works, so the 404 is about this call
                    raise RuntimeError(f"Odoo không có {model}.{method} (module chưa cài?)")
                log.info("JSON-2 not available, using XML-RPC")
                self.mode = "xmlrpc"
        return self._xmlrpc(model, method, dict(payload))

    def search_read(self, model, domain, fields, order=None, limit=None):
        payload = {"domain": domain, "fields": fields}
        if order:
            payload["order"] = order
        if limit:
            payload["limit"] = limit
        return self.call(model, "search_read", payload)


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


# ------------------------------------------- orders, refunds, menu ---
# Field names differ a little between Odoo versions and installed modules, so the
# functions below only request fields that exist (model_fields) and skip models
# whose module is not installed (has_model).

_MODELS = {}
_FIELDS = {}


def has_model(model):
    if model not in _MODELS:
        rows = odoo.search_read("ir.model", [["model", "=", model]], ["model"], limit=1)
        _MODELS[model] = bool(rows)
    return _MODELS[model]


def model_fields(model):
    if model not in _FIELDS:
        _FIELDS[model] = set(odoo.call(model, "fields_get", {"attributes": ["type"]}))
    return _FIELDS[model]


def pick(model, wanted):
    """Keep only the fields that exist on this model."""
    have = model_fields(model)
    return [f for f in wanted if f in have]


def first_field(model, *names):
    have = model_fields(model)
    return next((n for n in names if n in have), None)


def m2o(value):
    """Many2one [id, name] -> name."""
    return value[1] if isinstance(value, (list, tuple)) and len(value) > 1 else None


def local_dt(value):
    """Odoo UTC datetime string -> local 'YYYY-MM-DD HH:MM' (dates are returned as is)."""
    if not value:
        return None
    if len(value) <= 10:
        return value
    dt = datetime.strptime(value[:19], DT_FMT).replace(tzinfo=timezone.utc).astimezone(TZ)
    return dt.strftime("%Y-%m-%d %H:%M")


def names_of(model, ids):
    if not ids:
        return {}
    rows = odoo.search_read(model, [["id", "in", list(ids)]], ["display_name"])
    return {r["id"]: r["display_name"] for r in rows}


STATE_LABELS = {
    "sale": {"draft": "Báo giá", "sent": "Đã gửi báo giá", "sale": "Đã xác nhận",
             "done": "Đã khóa", "cancel": "Đã hủy"},
    "pos": {"draft": "Chưa thanh toán", "paid": "Đã thanh toán", "done": "Đã vào sổ",
            "invoiced": "Đã xuất hóa đơn", "cancel": "Đã hủy"},
    "purchase": {"draft": "Yêu cầu báo giá", "sent": "Đã gửi yêu cầu báo giá",
                 "to approve": "Chờ duyệt", "purchase": "Đã đặt mua", "done": "Đã khóa",
                 "cancel": "Đã hủy"},
    "mrp": {"draft": "Nháp", "confirmed": "Đã xác nhận", "progress": "Đang sản xuất",
            "to_close": "Chờ đóng", "done": "Hoàn thành", "cancel": "Đã hủy"},
    "picking": {"draft": "Nháp", "waiting": "Chờ hoạt động khác", "confirmed": "Đang chờ hàng",
                "assigned": "Sẵn sàng", "done": "Hoàn tất", "cancel": "Đã hủy"},
    "move": {"draft": "Nháp", "posted": "Đã vào sổ", "cancel": "Đã hủy"},
}
SUB_LABELS = {
    "invoice_status": {"upselling": "Có thể bán thêm", "invoiced": "Đã xuất hóa đơn",
                       "to invoice": "Chờ xuất hóa đơn", "no": "Chưa cần xuất hóa đơn"},
    "delivery_status": {"pending": "Chưa giao", "started": "Đang giao", "partial": "Giao một phần",
                        "full": "Đã giao đủ"},
    "receipt_status": {"pending": "Chưa nhận", "partial": "Nhận một phần", "full": "Đã nhận đủ"},
    "payment_state": {"not_paid": "Chưa thanh toán", "in_payment": "Đang thanh toán",
                      "paid": "Đã thanh toán", "partial": "Thanh toán một phần",
                      "reversed": "Đã đảo", "blocked": "Bị chặn"},
}

# kind -> model, partner/product field shown as "party", date candidates, extra status fields
ORDER_KINDS = {
    "sale": ("sale.order", "partner_id", ("date_order",),
             ("amount_total", "invoice_status", "delivery_status")),
    "pos": ("pos.order", "partner_id", ("date_order",),
            ("amount_total", "pos_reference", "session_id")),
    "purchase": ("purchase.order", "partner_id", ("date_order", "date_approve"),
                 ("amount_total", "invoice_status", "receipt_status")),
    "mrp": ("mrp.production", "product_id", ("date_start", "date_planned_start"),
            ("product_qty",)),
}


def _order_row(kind, rec, date_field):
    row = {"kind": kind, "ref": rec["name"], "date": local_dt(rec.get(date_field)),
           "status": STATE_LABELS[kind].get(rec["state"], rec["state"]), "state": rec["state"]}
    party = ORDER_KINDS[kind][1]
    row["product" if kind == "mrp" else "partner"] = m2o(rec.get(party)) or "Khách lẻ"
    for f in ("amount_total", "product_qty", "pos_reference"):
        if rec.get(f) not in (None, False):
            row[f] = rec[f]
    if rec.get("session_id"):
        row["session"] = m2o(rec["session_id"])
    for f, labels in SUB_LABELS.items():
        if rec.get(f):
            row[f] = labels.get(rec[f], rec[f])
    return row


def list_orders(kind="all", state=None, date_from=None, date_to=None, keyword=None, limit=20):
    """Orders with their status. kind: sale | pos | purchase | mrp | all (= sale + pos)."""
    d_to = parse_day(date_to, today())
    d_from = parse_day(date_from, d_to - timedelta(days=6))
    start, end = utc_bounds(d_from, d_to)
    kinds = ["sale", "pos"] if kind in (None, "", "all") else [kind]
    limit = min(int(limit or 20), 50)
    result, summary, skipped = [], {}, []

    for k in kinds:
        if k not in ORDER_KINDS:
            raise ValueError(f"kind phải là sale, pos, purchase, mrp hoặc all (nhận: {k})")
        model, party, date_names, extra = ORDER_KINDS[k]
        if not has_model(model):
            skipped.append(f"{k}: module chưa cài")
            continue
        date_field = first_field(model, *date_names)
        domain = []
        if date_field:
            domain += [[date_field, ">=", start], [date_field, "<", end]]
        if state:
            domain.append(["state", "=", state])
        if keyword:
            domain += ["|", ["name", "ilike", keyword], [f"{party}.name", "ilike", keyword]]
        fields = pick(model, ["name", "state", party, date_field] + list(extra))
        rows = odoo.search_read(model, domain, fields,
                                order=f"{date_field} desc" if date_field else None, limit=limit)
        for rec in rows:
            row = _order_row(k, rec, date_field)
            result.append(row)
            key = f"{k}: {row['status']}"
            summary[key] = summary.get(key, 0) + 1

    result.sort(key=lambda r: r["date"] or "", reverse=True)
    out = {"date_from": d_from.isoformat(), "date_to": d_to.isoformat(), "currency": "VND",
           "count_by_status": summary, "orders": result[:limit],
           "note": f"Tối đa {limit} đơn mỗi loại; thu hẹp ngày/trạng thái nếu cần xem thêm."}
    if skipped:
        out["skipped"] = skipped
    return out


# reference lookup: model, search fields, line model, line link field, line fields
DETAIL_SOURCES = [
    ("sale", "sale.order", ["name"], "sale.order.line", "order_id",
     ["product_id", "product_uom_qty", "qty_delivered", "qty_invoiced", "price_unit", "price_total",
      "display_type"]),
    ("pos", "pos.order", ["name", "pos_reference"], "pos.order.line", "order_id",
     ["product_id", "qty", "price_unit", "price_subtotal_incl", "refunded_orderline_id"]),
    ("purchase", "purchase.order", ["name"], "purchase.order.line", "order_id",
     ["product_id", "product_qty", "qty_received", "qty_invoiced", "price_unit", "price_total",
      "display_type"]),
    ("mrp", "mrp.production", ["name"], "stock.move", "raw_material_production_id",
     ["product_id", "product_uom_qty", "quantity", "quantity_done"]),
    ("invoice", "account.move", ["name"], "account.move.line", "move_id",
     ["product_id", "quantity", "price_unit", "price_total", "display_type"]),
]


def order_detail(reference):
    """Header + lines of one document found by its reference (S00012, POS order, P00003, WH/MO/..., INV/...)."""
    ref = (reference or "").strip()
    if not ref:
        raise ValueError("Cần mã đơn, ví dụ S00012")
    found = []
    for kind, model, keys, line_model, link, line_fields in DETAIL_SOURCES:
        if not has_model(model):
            continue
        domain = [[keys[0], "ilike", ref]] if len(keys) == 1 else \
            ["|", [keys[0], "ilike", ref], [keys[1], "ilike", ref]]
        head_fields = pick(model, ["name", "state", "partner_id", "product_id", "product_qty",
                                   "date_order", "date_start", "invoice_date", "amount_total",
                                   "pos_reference", "move_type", "payment_state", "invoice_status",
                                   "delivery_status", "receipt_status", "origin", "invoice_origin",
                                   "source_id", "client_order_ref"])
        for h in odoo.search_read(model, domain, head_fields, limit=3):
            state_kind = "move" if kind == "invoice" else kind
            doc = {"kind": kind, "ref": h["name"],
                   "status": STATE_LABELS[state_kind].get(h.get("state"), h.get("state")),
                   "partner": m2o(h.get("partner_id")), "product": m2o(h.get("product_id")),
                   "date": local_dt(h.get("date_order") or h.get("date_start") or h.get("invoice_date"))}
            for f in ("amount_total", "product_qty", "pos_reference", "move_type", "origin", "invoice_origin"):
                if h.get(f) not in (None, False):
                    doc[f] = h[f]
            if h.get("source_id"):
                doc["source"] = m2o(h["source_id"])            # sales channel, e.g. Zalo / Facebook
            if h.get("client_order_ref"):
                doc["customer_ref"] = h["client_order_ref"]   # e.g. chat conversation code
            for f, labels in SUB_LABELS.items():
                if h.get(f):
                    doc[f] = labels.get(h[f], h[f])
            lf = pick(line_model, line_fields)
            lines = []
            for ln in odoo.search_read(line_model, [[link, "=", h["id"]]], lf, limit=100):
                if ln.get("display_type") not in (None, False, "product"):
                    continue   # section / note / tax / payment-term lines
                if not ln.get("product_id"):
                    continue
                item = {"product": m2o(ln["product_id"])}
                for f in lf:
                    if f not in ("product_id", "display_type") and ln.get(f) not in (None, False):
                        item[f] = m2o(ln[f]) if isinstance(ln[f], list) else ln[f]
                lines.append(item)
            doc["lines"] = lines
            found.append({k: v for k, v in doc.items() if v is not None})
    if not found:
        return {"reference": ref, "found": [], "note": "Không tìm thấy chứng từ nào khớp mã này."}
    return {"reference": ref, "found": found[:5]}


def refunds(date_from=None, date_to=None, limit=20):
    """Refunds/returns: POS refunds, customer credit notes and stock returns."""
    d_to = parse_day(date_to, today())
    d_from = parse_day(date_from, d_to - timedelta(days=29))
    start, end = utc_bounds(d_from, d_to)
    limit = min(int(limit or 20), 50)
    out = {"date_from": d_from.isoformat(), "date_to": d_to.isoformat(), "currency": "VND"}

    if has_model("pos.order"):
        f = pick("pos.order", ["name", "pos_reference", "partner_id", "date_order", "amount_total",
                               "state", "refunded_order_id"])
        rows = odoo.search_read("pos.order",
                                [["amount_total", "<", 0], ["state", "!=", "cancel"],
                                 ["date_order", ">=", start], ["date_order", "<", end]],
                                f, order="date_order desc", limit=limit)
        out["pos_refunds"] = [{
            "ref": r["name"], "receipt": r.get("pos_reference"), "date": local_dt(r["date_order"]),
            "partner": m2o(r.get("partner_id")) or "Khách lẻ", "amount": r["amount_total"],
            "status": STATE_LABELS["pos"].get(r["state"], r["state"]),
            "refund_of": m2o(r.get("refunded_order_id"))} for r in rows]
        out["pos_refund_total"] = sum(r["amount_total"] for r in rows)

    f = pick("account.move", ["name", "partner_id", "invoice_date", "amount_total", "state",
                              "payment_state", "reversed_entry_id", "invoice_origin", "ref"])
    rows = odoo.search_read("account.move",
                            [["move_type", "=", "out_refund"], ["state", "!=", "cancel"],
                             ["invoice_date", ">=", d_from.isoformat()],
                             ["invoice_date", "<=", d_to.isoformat()]],
                            f, order="invoice_date desc", limit=limit)
    out["credit_notes"] = [{
        "ref": r["name"], "date": r.get("invoice_date"), "partner": m2o(r.get("partner_id")),
        "amount": r["amount_total"], "status": STATE_LABELS["move"].get(r["state"], r["state"]),
        "payment": SUB_LABELS["payment_state"].get(r.get("payment_state"), r.get("payment_state")),
        "refund_of": m2o(r.get("reversed_entry_id")) or r.get("invoice_origin"),
        "reason": r.get("ref") or None} for r in rows]
    out["credit_note_total"] = sum(r["amount_total"] for r in rows)

    if has_model("stock.picking") and "return_id" in model_fields("stock.picking"):
        f = pick("stock.picking", ["name", "partner_id", "scheduled_date", "date_done", "state",
                                   "origin", "return_id"])
        rows = odoo.search_read("stock.picking",
                                [["return_id", "!=", False],
                                 ["scheduled_date", ">=", start], ["scheduled_date", "<", end]],
                                f, order="scheduled_date desc", limit=limit)
        out["stock_returns"] = [{
            "ref": r["name"], "date": local_dt(r.get("date_done") or r.get("scheduled_date")),
            "partner": m2o(r.get("partner_id")), "return_of": m2o(r.get("return_id")),
            "status": STATE_LABELS["picking"].get(r["state"], r["state"])} for r in rows]
    return out


def menu(channel="all", keyword=None, category=None, limit=40):
    """Products for sale: POS menu, website shop, or both, with price, category and stock."""
    model = "product.template"
    domain = [["sale_ok", "=", True]]
    have = model_fields(model)
    if channel == "pos" and "available_in_pos" in have:
        domain.append(["available_in_pos", "=", True])
    elif channel == "website" and "is_published" in have:
        domain.append(["is_published", "=", True])
    if keyword:
        domain.append(["name", "ilike", keyword])
    pos_cat = first_field(model, "pos_categ_ids", "pos_categ_id")
    fields = pick(model, ["name", "list_price", "available_in_pos", "is_published", "categ_id",
                          "public_categ_ids", "qty_available", "is_storable", "type",
                          "uom_id"] + ([pos_cat] if pos_cat else []))
    rows = odoo.search_read(model, domain, fields, order="name asc", limit=200)

    def ids(v):
        if not v:
            return []
        return [v[0]] if isinstance(v, list) and len(v) == 2 and isinstance(v[1], str) else list(v)

    pos_names = names_of("pos.category", {i for r in rows for i in ids(r.get(pos_cat))}) \
        if pos_cat and has_model("pos.category") else {}
    web_names = names_of("product.public.category", {i for r in rows for i in ids(r.get("public_categ_ids"))}) \
        if "public_categ_ids" in fields else {}

    items = []
    for r in rows:
        item = {"product": r["name"], "price": r.get("list_price"),
                "pos": r.get("available_in_pos"), "website": r.get("is_published"),
                "pos_categories": [pos_names.get(i) for i in ids(r.get(pos_cat))],
                "website_categories": [web_names.get(i) for i in ids(r.get("public_categ_ids"))],
                "category": m2o(r.get("categ_id"))}
        if r.get("is_storable") or r.get("type") == "product":
            item["stock"] = r.get("qty_available")
        if category:
            cats = item["pos_categories"] + item["website_categories"] + [item["category"]]
            if not any(c and category.lower() in c.lower() for c in cats):
                continue
        items.append({k: v for k, v in item.items() if v not in (None, [], False) or k in ("pos", "website")})
    limit = min(int(limit or 40), 80)
    return {"channel": channel or "all", "currency": "VND", "total_found": len(items),
            "products": items[:limit]}


def customer_info(keyword, limit=5):
    """Customer lookup by name/phone/email: tier tags, loyalty points, order count and spend.
    Phone and email are search keys only and are not returned (kept out of the LLM)."""
    if not keyword:
        raise ValueError("Cần tên, số điện thoại hoặc email khách hàng")
    model = "res.partner"
    keys = [k for k in ("name", "phone", "mobile", "email") if k in model_fields(model)]
    domain = ["|"] * (len(keys) - 1) + [[k, "ilike", keyword] for k in keys]
    rows = odoo.search_read(model, domain, pick(model, ["name", "category_id"]),
                            limit=min(int(limit or 5), 10))
    if not rows:
        return {"keyword": keyword, "customers": [], "note": "Không tìm thấy khách hàng."}
    pids = [r["id"] for r in rows]
    tags = names_of("res.partner.category", {t for r in rows for t in (r.get("category_id") or [])})

    points = {}
    if has_model("loyalty.card"):
        for c in odoo.search_read("loyalty.card", [["partner_id", "in", pids]],
                                  pick("loyalty.card", ["partner_id", "points", "program_id"])):
            pid = c["partner_id"][0]
            points.setdefault(pid, []).append({"program": m2o(c.get("program_id")),
                                               "points": c.get("points")})

    stats = {pid: {"orders": 0, "spent": 0.0, "last_order": None} for pid in pids}
    for kind, model_o, states in (("pos", "pos.order", ["paid", "done", "invoiced"]),
                                  ("sale", "sale.order", ["sale", "done"])):
        if not has_model(model_o):
            continue
        for o in odoo.search_read(model_o, [["partner_id", "in", pids], ["state", "in", states]],
                                  ["partner_id", "amount_total", "date_order"], limit=1000):
            st = stats.get(o["partner_id"][0] if o.get("partner_id") else None)
            if st is None:
                continue
            st["orders"] += 1
            st["spent"] += o["amount_total"]
            d = local_dt(o["date_order"])
            if d and (st["last_order"] is None or d > st["last_order"]):
                st["last_order"] = d

    customers = []
    for r in rows:
        customers.append({k: v for k, v in {
            # phone/email are only used for searching, never sent to the LLM
            "name": r["name"],
            "tags": [tags.get(t) for t in (r.get("category_id") or [])],
            "loyalty": points.get(r["id"], []), **stats[r["id"]]}.items() if v not in (None, [])})
    return {"keyword": keyword, "currency": "VND", "customers": customers}


COMPLAINT_TEAM_WORDS = ("chăm sóc", "cskh")
CLOSED_STAGE_WORDS = ("đã đóng", "won", "closed")


def _plain(html, size=200):
    import re
    text = re.sub(r"<[^>]+>", " ", html or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text[:size] + ("…" if len(text) > size else "") if text else None


def complaints(status="open", keyword=None, limit=20):
    """After-sales complaints = CRM records of the customer care team (Chăm sóc khách hàng / CSKH).
    status: open (not closed) | closed | all."""
    if not has_model("crm.lead"):
        return {"complaints": [], "note": "Odoo chưa cài CRM nên không có hồ sơ khiếu nại."}
    teams = [t for t in odoo.search_read("crm.team", [], ["name"])
             if any(w in (t["name"] or "").lower() for w in COMPLAINT_TEAM_WORDS)]
    if not teams:
        return {"complaints": [], "note": "Không tìm thấy đội Chăm sóc khách hàng trong CRM."}
    domain = [["team_id", "in", [t["id"] for t in teams]]]
    if keyword:
        domain += ["|", ["name", "ilike", keyword], ["partner_id.name", "ilike", keyword]]
    f = pick("crm.lead", ["name", "partner_id", "stage_id", "user_id", "create_date",
                          "date_last_stage_update", "description"])
    rows = odoo.search_read("crm.lead", domain, f, order="create_date desc", limit=200)

    def is_closed(r):
        return any(w in (m2o(r.get("stage_id")) or "").lower() for w in CLOSED_STAGE_WORDS)

    if status == "open":
        rows = [r for r in rows if not is_closed(r)]
    elif status == "closed":
        rows = [r for r in rows if is_closed(r)]
    count = {}
    for r in rows:
        stage = m2o(r.get("stage_id")) or "Chưa có giai đoạn"
        count[stage] = count.get(stage, 0) + 1
    items = [{k: v for k, v in {
        "id": r["id"], "title": r["name"], "customer": m2o(r.get("partner_id")) or "Chưa gắn khách",
        "stage": m2o(r.get("stage_id")), "assignee": m2o(r.get("user_id")),
        "created": local_dt(r.get("create_date")),
        "stage_changed": local_dt(r.get("date_last_stage_update")),
        "content": _plain(r.get("description"))}.items() if v not in (None, "")}
        for r in rows[:min(int(limit or 20), 50)]]
    return {"team": ", ".join(t["name"] for t in teams), "status": status,
            "total": len(rows), "count_by_stage": count, "complaints": items}
