"""
Fixed answers for the website chat (no network, no Odoo).

answer(question, catalog) returns a reply string, or None when the question is not a
clear fixed question; the caller then asks the AI.
catalog: list of {"name": str, "prices": [float], "qty": float}, one item per published product.
"""

import re
import unicodedata

OPEN_HOURS = "7:30 – 21:00 hằng ngày"
ADDRESS = "127 Võ Văn Ngân, Linh Chiểu, Thủ Đức, TP. Hồ Chí Minh"
PHONE = "028 3722 5986"

# Phrases are written without diacritics, as produced by norm().
HOURS = ["may gio", "gio mo cua", "gio dong cua", "mo cua", "dong cua", "gio lam viec",
         "mo luc", "dong luc", "lam den may gio"]
CONTACT = ["dia chi", "o dau", "cho nao", "so dien thoai", "dien thoai", "sdt", "hotline", "lien he"]
STOCK = ["con bao nhieu", "con khong", "con ko", "con k", "con hang", "het hang", "het chua",
         "so luong", "con"]
PRICE = ["gia bao nhieu", "bao nhieu tien", "nhieu tien", "bao nhieu", "gia ca", "gia", "bn"]
SUGGEST = ["goi y", "nen mua", "nen an", "nen chon", "co gi ngon", "co nhung gi", "ban gi",
           "mon gi", "loai gi", "banh gi", "menu", "thuc don", "ngon"]
# Words that carry no meaning of their own in these questions.
FILLER = {"banh", "tiem", "shop", "cua", "hang", "quan", "minh", "em", "anh", "chi", "ban", "oi",
          "a", "ah", "nhe", "nha", "vay", "the", "nao", "khong", "ko", "k", "hong", "hok", "co",
          "la", "cho", "hoi", "xin", "vui", "long", "giup", "voi", "hom", "nay", "bay", "gio",
          "hien", "tai", "luc", "gi", "mon", "loai", "cai", "chiec", "ve", "nhi", "ha", "va",
          "cac", "nhung", "de", "duoc", "khoang", "tam", "muon", "can", "toi", "ad", "admin", "may"}
BUDGET = re.compile(r"\b(?:duoi|toi da|khong qua|it hon|re hon)\s*(\d+(?:[.,]\d{3})*)\s*(k|nghin|ngan|d|dong|vnd)?\b")


def norm(text):
    """Lowercase, no diacritics, đ -> d, punctuation -> spaces."""
    text = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def money(v):
    return f"{v:,.0f}đ".replace(",", ".")


def _take(s, phrases):
    """Remove every phrase found in padded string s; return (s, found?)."""
    found = False
    for p in sorted(phrases, key=len, reverse=True):
        while f" {p} " in s:
            s, found = s.replace(f" {p} ", " ", 1), True
    return s, found


def _match_products(words, catalog):
    """Products sharing the most name words with the question (word 'banh' ignored)."""
    best, hits, used = 0, [], set()
    for item in catalog:
        keys = set(norm(item["name"]).split()) - {"banh"}
        common = keys & words
        if len(common) > best:
            best, hits, used = len(common), [item], set(common)
        elif common and len(common) == best:
            hits.append(item)
            used |= common
    return hits, used


def _price(item):
    lo, hi = min(item["prices"]), max(item["prices"])
    return money(lo) if lo == hi else f"{money(lo)} – {money(hi)} (tùy cỡ)"


def _qty(item):
    return f"còn {item['qty']:g} cái" if item["qty"] > 0 else "đang hết hàng"


def answer(question, catalog):
    q = norm(question)
    budget = None
    if m := BUDGET.search(q):
        n = float(m.group(1).replace(".", "").replace(",", ""))
        budget = n * 1000 if m.group(2) in ("k", "nghin", "ngan") or n < 1000 else n
        q = q.replace(m.group(0), " ")
    s = f" {q} "
    s, hours = _take(s, HOURS)
    s, contact = _take(s, CONTACT)
    s, stock = _take(s, STOCK)
    s, price = _take(s, PRICE)
    s, suggest = _take(s, SUGGEST)
    words = set(s.split())
    products, used = _match_products(words, catalog) if (stock or price) else ([], set())
    if words - used - FILLER:
        return None  # something else is asked too: let the AI answer

    if products and not (hours or contact or suggest or budget):
        lines = []
        for p in products[:6]:
            parts = ([_price(p)] if price else []) + ([_qty(p)] if stock else [])
            lines.append(f"• {p['name']}: " + ", ".join(parts))
        return "\n".join(lines)
    if (suggest or budget) and not (hours or contact or stock or price):
        pool = [p for p in catalog if p["qty"] > 0 and (budget is None or min(p["prices"]) <= budget)]
        if not pool:
            return "Hiện chưa có món phù hợp đang còn hàng. Bạn gọi " + PHONE + " để tiệm tư vấn nhé."
        pool.sort(key=lambda p: min(p["prices"]) if budget else -p["qty"])
        return "Gợi ý cho bạn:\n" + "\n".join(f"• {p['name']}: {_price(p)}" for p in pool[:3])
    if (hours or contact) and not (stock or price or suggest or budget):
        out = []
        if hours:
            out.append(f"Tiệm mở cửa {OPEN_HOURS}.")
        if contact:
            out.append(f"Địa chỉ: {ADDRESS}. Điện thoại: {PHONE}.")
        return " ".join(out)
    return None
