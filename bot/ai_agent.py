"""
AI layer: free-text questions -> LLM with tool calling -> read-only Odoo data -> answer.

Uses the OpenAI-compatible Chat Completions format, so it works with DeepSeek
(default), OpenAI, Gemini's OpenAI endpoint, etc. Switch provider in .env:
    AI_BASE_URL, AI_API_KEY, AI_MODEL
Providers that only expose the OpenAI Responses API (/v1/responses) are supported
with AI_API_STYLE=responses. Internally the agent always works with Chat
Completions-style messages; _chat() converts to/from the Responses format.
"""

import os
import json
import time
import logging

import requests

import odoo_data

log = logging.getLogger("ai-agent")

AI_BASE_URL = os.environ.get("AI_BASE_URL", "https://api.deepseek.com").rstrip("/")
AI_API_KEY = os.environ.get("AI_API_KEY", "")
# One model, or several separated by commas: the next ones are fallbacks when the
# first is overloaded (HTTP 429/503), e.g. "gemini-3.8-flash,gemini-3.5-flash-lite"
AI_MODELS = [m.strip() for m in os.environ.get("AI_MODEL", "deepseek-flash").split(",") if m.strip()]
RETRY_STATUS = {429, 500, 502, 503, 504}
AI_RETRIES = int(os.environ.get("AI_RETRIES", "1"))  # tries per model before moving on
AI_TIMEOUT = int(os.environ.get("AI_TIMEOUT", "120"))  # seconds per request
COOLDOWN_SECONDS = 600   # skip an overloaded model for 10 minutes
_busy_until = {}         # model -> timestamp
MAX_TOOL_ROUNDS = 5      # safety limit on tool-call loops per question
HISTORY_TURNS = 10       # messages kept per chat for follow-up questions
# "chat" = POST /chat/completions (default), "responses" = POST /responses
AI_API_STYLE = os.environ.get("AI_API_STYLE", "chat").strip().lower()
if AI_API_STYLE not in ("chat", "responses"):
    raise ValueError("AI_API_STYLE must be 'chat' or 'responses'")

SYSTEM_PROMPT = """Bạn là trợ lý quản lý của tiệm Bánh ngon Tini, trả lời bằng tiếng Việt, ngắn gọn, rõ ràng.
- Hôm nay là {today}. Múi giờ Việt Nam.
- Chỉ dùng số liệu lấy từ công cụ (tool). Không tự bịa số. Nếu công cụ không có dữ liệu cần thiết, nói rõ là không có.
- Bạn chỉ có quyền ĐỌC dữ liệu, không thể sửa, tạo hay xóa gì trong Odoo.
- Tiền tệ là VND, viết dạng 1.250.000đ.
- Khi phù hợp, đưa ra 1-2 gợi ý hành động ngắn (ví dụ: ưu tiên dùng lô sắp hết hạn, nhập thêm hàng sắp hết).
- Định dạng cho Telegram: dùng <b>đậm</b> và gạch đầu dòng "•", không dùng Markdown (** hay #)."""

# Tool schemas (OpenAI function-calling format) -> python functions in odoo_data
TOOLS = [
    {"type": "function", "function": {
        "name": "expiring_lots",
        "description": "Danh sách lô hàng còn tồn đã hết hạn hoặc sắp hết hạn trong N ngày tới (days_left âm = đã hết hạn).",
        "parameters": {"type": "object", "properties": {
            "days": {"type": "integer", "description": "Số ngày tới cần xét, mặc định 3"}}}}},
    {"type": "function", "function": {
        "name": "cashflow",
        "description": "Tổng thu (POS + hóa đơn bán) và chi (hóa đơn mua) trong khoảng ngày. Không truyền ngày = hôm nay.",
        "parameters": {"type": "object", "properties": {
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD"}}}}},
    {"type": "function", "function": {
        "name": "top_products",
        "description": "Sản phẩm bán chạy nhất theo doanh thu (POS + đơn bán) trong khoảng ngày. Mặc định 7 ngày gần nhất.",
        "parameters": {"type": "object", "properties": {
            "date_from": {"type": "string", "description": "YYYY-MM-DD"},
            "date_to": {"type": "string", "description": "YYYY-MM-DD"},
            "limit": {"type": "integer", "description": "Số sản phẩm, mặc định 5"}}}}},
    {"type": "function", "function": {
        "name": "stock_levels",
        "description": "Tồn kho hiện tại của sản phẩm/nguyên liệu. Lọc theo từ khóa tên và/hoặc số lượng tối đa (để tìm hàng sắp hết).",
        "parameters": {"type": "object", "properties": {
            "keyword": {"type": "string", "description": "Từ khóa tên sản phẩm, ví dụ 'sữa'"},
            "max_qty": {"type": "number", "description": "Chỉ lấy sản phẩm có tồn <= số này"}}}}},
]
TOOL_FUNCS = {
    "expiring_lots": odoo_data.expiring_lots,
    "cashflow": odoo_data.cashflow,
    "top_products": odoo_data.top_products,
    "stock_levels": odoo_data.stock_levels,
}

_history = {}  # chat_id -> list of user/assistant messages (in memory only)


def enabled():
    return bool(AI_API_KEY)


# ------------------------------------------- Responses API adapter ---

def _responses_tools(tools):
    """Chat tools {"type":"function","function":{...}} -> Responses flat format."""
    out = []
    for t in tools or []:
        f = t["function"]
        out.append({"type": "function", "name": f["name"],
                    "description": f.get("description", ""),
                    "parameters": f.get("parameters", {"type": "object", "properties": {}})})
    return out


def _responses_body(model, messages, tools=None):
    """Chat Completions-style messages -> Responses API request body."""
    instructions, items = [], []
    for m in messages:
        role = m.get("role")
        if role == "system":
            instructions.append(m.get("content") or "")
        elif role == "tool":
            items.append({"type": "function_call_output",
                          "call_id": m["tool_call_id"],
                          "output": m.get("content") or ""})
        elif role == "assistant":
            if m.get("content"):
                items.append({"role": "assistant", "content": m["content"]})
            for c in m.get("tool_calls") or []:
                # no "id" field on purpose: ids would require the matching reasoning items
                items.append({"type": "function_call", "call_id": c["id"],
                              "name": c["function"]["name"],
                              "arguments": c["function"].get("arguments") or "{}"})
        else:  # user
            items.append({"role": "user", "content": m.get("content") or ""})
    # reasoning models reject "temperature", so it is not sent here
    body = {"model": model, "input": items, "store": False}
    if instructions:
        body["instructions"] = "\n\n".join(instructions)
    if tools:
        body["tools"] = _responses_tools(tools)
    return body


def _responses_to_message(data):
    """Responses API result -> Chat Completions-style assistant message."""
    texts, calls = [], []
    for item in data.get("output") or []:
        kind = item.get("type")
        if kind == "message":
            for part in item.get("content") or []:
                if part.get("type") in ("output_text", "text") and part.get("text"):
                    texts.append(part["text"])
        elif kind == "function_call":
            calls.append({"id": item.get("call_id") or item.get("id") or item.get("name"),
                          "type": "function",
                          "function": {"name": item["name"],
                                       "arguments": item.get("arguments") or "{}"}})
        # "reasoning" and other item types are ignored
    if not texts and data.get("output_text"):
        texts.append(data["output_text"])
    msg = {"role": "assistant", "content": "\n".join(texts) or None}
    if calls:
        msg["tool_calls"] = calls
    return msg


def _chat(messages, tools=None):
    """Call the chat API; retry temporary errors, then fall back to the next model."""
    last_error = None
    now = time.time()
    # models not in cooldown first; if all are cooling down, still try them all
    models = [m for m in AI_MODELS if _busy_until.get(m, 0) <= now] or AI_MODELS
    for model in models:
        if AI_API_STYLE == "responses":
            url, body = f"{AI_BASE_URL}/responses", _responses_body(model, messages, tools)
        else:
            url = f"{AI_BASE_URL}/chat/completions"
            body = {"model": model, "messages": messages, "temperature": 0.3}
            if tools:
                body["tools"] = tools
        for attempt in range(max(1, AI_RETRIES)):
            try:
                r = requests.post(
                    url,
                    json=body,
                    headers={"Authorization": f"Bearer {AI_API_KEY}"},
                    timeout=AI_TIMEOUT,
                )
            except requests.RequestException as e:   # network hiccup -> retry
                last_error = str(e)
                time.sleep(1)
                continue
            if r.status_code < 400:
                data = r.json()
                if AI_API_STYLE == "responses":
                    return _responses_to_message(data)
                return data["choices"][0]["message"]
            last_error = f"{model} -> HTTP {r.status_code}: {r.text[:200]}"
            if r.status_code not in RETRY_STATUS:
                raise RuntimeError(f"AI API error {last_error}")   # 400/401/404: retrying won't help
            log.warning("AI busy: %s (try %d)", model, attempt + 1)
            if attempt + 1 < AI_RETRIES:
                time.sleep(1)
        _busy_until[model] = time.time() + COOLDOWN_SECONDS
        log.warning("Model %s unavailable, skipping it for %ds", model, COOLDOWN_SECONDS)
    raise RuntimeError(f"AI đang quá tải, thử lại sau ít phút. ({last_error})")


def _run_tool(call):
    name = call["function"]["name"]
    try:
        args = json.loads(call["function"].get("arguments") or "{}")
        log.info("tool %s %s", name, args)
        result = TOOL_FUNCS[name](**args)
    except Exception as e:  # give the error to the model instead of crashing
        result = {"error": str(e)}
    # some providers may omit the id -> fall back to the tool name
    return {"role": "tool", "tool_call_id": call.get("id") or name,
            "content": json.dumps(result, ensure_ascii=False, default=str)}


def ask(chat_id, question):
    """Answer a free-text question, letting the model call read-only Odoo tools."""
    system = {"role": "system", "content": SYSTEM_PROMPT.format(today=odoo_data.today().isoformat())}
    history = _history.setdefault(chat_id, [])
    messages = [system] + history + [{"role": "user", "content": question}]

    for _ in range(MAX_TOOL_ROUNDS):
        msg = _chat(messages, TOOLS)
        # Keep the assistant message as returned (incl. reasoning fields some providers require)
        messages.append({k: v for k, v in msg.items() if v is not None})
        calls = msg.get("tool_calls") or []
        if not calls:
            answer = msg.get("content") or "(AI không trả lời)"
            history += [{"role": "user", "content": question},
                        {"role": "assistant", "content": answer}]
            del history[:-HISTORY_TURNS]
            return answer
        for call in calls:
            messages.append(_run_tool(call))
    return "⚠️ Câu hỏi cần quá nhiều bước tra cứu, bạn hỏi cụ thể hơn nhé."


def reset(chat_id):
    _history.pop(chat_id, None)


def daily_insight(report_data):
    """2-3 line commentary for the morning report, from data already fetched."""
    msg = _chat([
        {"role": "system", "content": SYSTEM_PROMPT.format(today=odoo_data.today().isoformat())},
        {"role": "user", "content":
            "Dữ liệu báo cáo sáng nay (JSON):\n"
            + json.dumps(report_data, ensure_ascii=False, default=str)
            + "\n\nViết tối đa 3 gạch đầu dòng nhận xét quan trọng nhất và việc nên làm hôm nay."},
    ])
    return msg.get("content") or ""
