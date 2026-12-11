"""
Odoo -> Telegram bot with AI (Bánh ngon Tini).

- Daily report (default 07:00): expiring lots + cash flow (today vs yesterday) + AI insight.
- Commands: /start /hethan /thuchi /baocao /xoa
- Any other text message is answered by the AI, which reads Odoo through read-only tools.

Run from the project root:
      python bot/bot.py              (bot)
      python bot/bot.py test         (print report in terminal, no Telegram)
      python bot/bot.py ask "câu hỏi"   (ask the AI in terminal, no Telegram)
"""

import os
import sys
import time
import logging
from datetime import datetime, timedelta


def load_env(path):
    """Minimal .env loader (KEY=VALUE per line)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


# .env must be loaded before importing modules that read the config
_HERE = os.path.dirname(os.path.abspath(__file__))
# .env lives in the project root (one level up); a .env next to bot.py also works
for _path in (os.path.join(_HERE, ".env"), os.path.join(os.path.dirname(_HERE), ".env")):
    load_env(_path)

import requests  # noqa: E402
import odoo_data  # noqa: E402
import ai_agent  # noqa: E402

TG_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
TG_CHAT_IDS = [c.strip() for c in os.environ.get("TELEGRAM_CHAT_ID", "").split(",") if c.strip()]
EXPIRY_DAYS = int(os.environ.get("EXPIRY_WARNING_DAYS", "3"))
REPORT_TIME = os.environ.get("DAILY_REPORT_TIME", "07:00")
TG_API = f"https://api.telegram.org/bot{TG_TOKEN}"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("bot")


# ------------------------------------------------------------ format ---

def money(v):
    return f"{v:,.0f}đ".replace(",", ".")


EXPIRY_GROUP_OVER = 8  # more lots than this in a section -> one line per product


def fmt_expiry(data):
    lots = data["lots"]
    if not lots:
        return f"✅ <b>Hạn sử dụng</b>\nKhông có lô nào hết hạn trong {data['window_days']} ngày tới."
    expired = [l for l in lots if l["days_left"] < 0]
    soon = [l for l in lots if l["days_left"] >= 0]

    def line(l):
        exp = datetime.fromisoformat(l["expiration_date"]).strftime("%d/%m/%Y")
        tail = f"<b>quá {-l['days_left']} ngày</b>" if l["days_left"] < 0 else f"còn {l['days_left']} ngày"
        return f"• {l['product']}\n   Lô {l['lot']} · SL {l['qty']:g} · HSD {exp} ({tail})"

    def grouped(section):
        """Many lots -> one line per product (lot count, total qty, worst date) so the alert stays readable."""
        by_product = {}
        for l in section:
            by_product.setdefault(l["product"], []).append(l)
        rows = []
        for product, items in sorted(by_product.items(), key=lambda kv: min(i["days_left"] for i in kv[1])):
            worst = min(i["days_left"] for i in items)
            qty = sum(i["qty"] for i in items)
            tail = f"<b>quá tới {-worst} ngày</b>" if worst < 0 else f"sớm nhất còn {worst} ngày"
            rows.append(f"• {product}: {len(items)} lô · SL {qty:g} ({tail})")
        return rows

    def body(section):
        return "\n".join(grouped(section) if len(section) > EXPIRY_GROUP_OVER else map(line, section))

    parts = ["⚠️ <b>Hạn sử dụng</b>"]
    if expired:
        parts.append(f"\n🔴 <b>Đã hết hạn ({len(expired)} lô)</b>\n" + body(expired))
    if soon:
        parts.append(f"\n🟠 <b>Sắp hết hạn trong {data['window_days']} ngày ({len(soon)} lô)</b>\n" + body(soon))
    if expired:
        parts.append("\n👉 Lô đã hết hạn cần xuất hủy (scrap) để không bán nhầm.")
    return "\n".join(parts)


def fmt_cashflow(c):
    day = datetime.fromisoformat(c["date_to"]).strftime("%d/%m/%Y")
    icon = "📈" if c["net"] >= 0 else "📉"
    return (
        f"💰 <b>Thu chi ngày {day}</b>\n"
        f"• Thu POS: {money(c['income_pos'])} ({c['pos_orders']} đơn)\n"
        f"• Thu hóa đơn bán: {money(c['income_invoices'])} ({c['customer_invoices']} HĐ)\n"
        f"• Chi hóa đơn mua: {money(c['expense_vendor_bills'])} ({c['vendor_bills']} HĐ)\n"
        f"{icon} <b>Chênh lệch: {money(c['net'])}</b>"
    )


def build_report(with_ai=True):
    t = odoo_data.today()
    expiry = odoo_data.expiring_lots(EXPIRY_DAYS)
    today_cf = odoo_data.cashflow(t, t)
    text = f"📋 <b>Báo cáo Bánh ngon Tini</b>\n\n{fmt_expiry(expiry)}\n\n{fmt_cashflow(today_cf)}"
    if with_ai and ai_agent.enabled():
        try:
            y = t - timedelta(days=1)
            insight = ai_agent.daily_insight({
                "expiring_lots": expiry,
                "cashflow_today": today_cf,
                "cashflow_yesterday": odoo_data.cashflow(y, y),
                "top_products_7_days": odoo_data.top_products(t - timedelta(days=6), t),
            })
            text += f"\n\n🤖 <b>AI nhận xét</b>\n{insight}"
        except Exception as e:
            log.exception("AI insight failed")
            text += f"\n\n🤖 (Không lấy được nhận xét AI: {e})"
    return text


# ---------------------------------------------------------- telegram ---

def split_message(text, limit=4000):
    """Split on line breaks (Telegram limit 4096) so no chunk cuts an HTML tag in half."""
    chunks, cur = [], ""
    for ln in text.split("\n"):
        while len(ln) > limit:  # a single very long line: hard cut as a last resort
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(ln[:limit])
            ln = ln[limit:]
        if cur and len(cur) + 1 + len(ln) > limit:
            chunks.append(cur)
            cur = ln
        else:
            cur = f"{cur}\n{ln}" if cur else ln
    if cur:
        chunks.append(cur)
    return chunks


def tg_send(chat_id, text):
    for chunk in split_message(text):
        r = requests.post(f"{TG_API}/sendMessage",
                          json={"chat_id": chat_id, "text": chunk, "parse_mode": "HTML"}, timeout=30)
        if r.status_code == 400:  # AI output with broken HTML -> resend as plain text
            requests.post(f"{TG_API}/sendMessage", json={"chat_id": chat_id, "text": chunk}, timeout=30)


def tg_typing(chat_id):
    requests.post(f"{TG_API}/sendChatAction", json={"chat_id": chat_id, "action": "typing"}, timeout=10)


COMMANDS = {
    "/hethan": lambda: fmt_expiry(odoo_data.expiring_lots(EXPIRY_DAYS)),
    "/thuchi": lambda: fmt_cashflow(odoo_data.cashflow()),
    "/baocao": lambda: build_report(with_ai=True),
}
HELP = ("Lệnh: /hethan · /thuchi · /baocao · /xoa (xóa lịch sử hỏi AI)\n"
        "Hoặc hỏi tự do, ví dụ: <i>Tuần này bánh nào bán chạy nhất?</i>")


BOT_USERNAME = None


def bot_username():
    """Bot's own @username (lowercase), fetched once from Telegram."""
    global BOT_USERNAME
    if BOT_USERNAME is None:
        r = requests.get(f"{TG_API}/getMe", timeout=10).json()
        BOT_USERNAME = r["result"]["username"].lower()
    return BOT_USERNAME


def addressed_to_bot(msg, text):
    """In groups, only react to commands, @mentions of the bot, or replies to the bot."""
    if msg.get("chat", {}).get("type") == "private":
        return True
    if text.startswith("/"):
        return True
    if f"@{bot_username()}" in text.lower():
        return True
    reply = msg.get("reply_to_message") or {}
    return (reply.get("from") or {}).get("username", "").lower() == bot_username()


def strip_mention(text):
    """Remove '@botname' (any letter case) from a message."""
    import re
    return re.sub(rf"@{re.escape(bot_username())}", "", text, flags=re.IGNORECASE).strip() or text


def handle_update(update):
    msg = update.get("message") or {}
    chat_id = str(msg.get("chat", {}).get("id", ""))
    text = (msg.get("text") or "").strip()
    if not chat_id or not text:
        return
    if not addressed_to_bot(msg, text):
        return  # group chatter not meant for the bot
    if not text.startswith("/"):
        text = strip_mention(text)
    cmd = text.split()[0].split("@")[0]

    if cmd == "/start":
        tg_send(chat_id, f"Xin chào! Chat ID của bạn là: <code>{chat_id}</code>\n{HELP}")
        return
    if chat_id not in TG_CHAT_IDS:  # business data must not leak to strangers
        tg_send(chat_id, "⛔ Chat này chưa được cấp quyền.")
        return

    try:
        if cmd == "/xoa":
            ai_agent.reset(chat_id)
            tg_send(chat_id, "🧹 Đã xóa lịch sử hội thoại với AI.")
        elif cmd in COMMANDS:
            tg_typing(chat_id)
            tg_send(chat_id, COMMANDS[cmd]())
        elif text.startswith("/"):
            tg_send(chat_id, HELP)
        elif ai_agent.enabled():
            tg_typing(chat_id)
            tg_send(chat_id, ai_agent.ask(chat_id, text))
        else:
            tg_send(chat_id, "AI chưa được bật (thiếu AI_API_KEY trong .env).\n" + HELP)
    except Exception as e:
        log.exception("handling failed")
        tg_send(chat_id, f"❌ Lỗi: {e}")


def main():
    log.info("Bot started. AI: %s. Daily report at %s", "ON" if ai_agent.enabled() else "OFF", REPORT_TIME)
    offset, last_report_day = None, None
    while True:
        now = datetime.now(odoo_data.TZ)
        if now.strftime("%H:%M") >= REPORT_TIME and last_report_day != now.date():
            try:
                report = build_report()
                for cid in TG_CHAT_IDS:
                    tg_send(cid, report)
                log.info("Daily report sent")
            except Exception:
                log.exception("daily report failed")
            last_report_day = now.date()
        try:
            r = requests.get(f"{TG_API}/getUpdates", params={"timeout": 25, "offset": offset}, timeout=35)
            for upd in r.json().get("result", []):
                offset = upd["update_id"] + 1
                handle_update(upd)
        except Exception:
            log.exception("polling error")
            time.sleep(5)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "test":
        print(build_report())
    elif len(sys.argv) > 2 and sys.argv[1] == "ask":
        print(ai_agent.ask("cli", " ".join(sys.argv[2:])))
    else:
        main()
