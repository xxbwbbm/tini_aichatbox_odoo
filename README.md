# Odoo AI Agent — Telegram assistant for a small bakery ERP

A Telegram bot that lets a shop owner ask questions about their business in plain Vietnamese
and get answers grounded in live ERP data. An LLM decides which read-only tools to call
against **Odoo 20 Community**, then writes the answer. It also pushes a daily report
(expiring lots, income/expenses, AI commentary).

> Context: the Odoo system ("Bánh ngon Tini" bakery) is a **group course project** at UIT.
> This repository is my **personal** part: the AI agent, its tools and its evaluation.

## Architecture

```mermaid
flowchart LR
    U[Telegram<br/>private chat / group] -- command or question --> B[bot/bot.py<br/>commands, 07:00 report]
    B -- answer --> U
    B --> A[bot/ai_agent.py<br/>tool-calling loop]
    A <-- chat completions --> L[LLM provider<br/>Gemini / DeepSeek / Ollama]
    A --> D[bot/odoo_data.py<br/>read-only tools]
    B --> D
    D -- JSON-2 API, XML-RPC fallback --> O[(Odoo 20 Community)]
```

## Features

| Feature | Details |
|---|---|
| Tool calling | 9 read-only tools: `expiring_lots`, `cashflow`, `top_products`, `stock_levels`, `list_orders` (sale / POS / purchase / manufacturing orders with status), `order_detail`, `refunds` (POS refunds, credit notes, stock returns), `menu` (POS / website products), `customer_info` |
| Provider-agnostic | Any OpenAI-compatible endpoint (Chat Completions or Responses API); switch provider in `.env` |
| Resilience | Retry, fallback model list, 10-minute cooldown for overloaded models |
| Safety | AI has no write tool; only whitelisted Telegram chat ids get answers; customer lookup returns name, tier, points and order stats only (phone/email are search keys, never sent to the LLM) |
| Commands | `/hethan` (expiry), `/thuchi` (cash flow), `/baocao` (full report + AI insight), `/xoa` (reset history) |

## Quick start

```bash
pip install -r requirements.txt
cp .env.example .env          # fill in Odoo, Telegram and AI keys
python bot/bot.py test        # print the report, no Telegram needed
python bot/bot.py ask "tuần này bánh nào bán chạy nhất?"
python bot/bot.py             # run the bot
```

On Windows, double-click `run_bot.bat`. To run 24/7 on a server with Docker, see [deploy/README.md](deploy/README.md). Vietnamese setup guide: [docs/huong-dan-cai-dat.md](docs/huong-dan-cai-dat.md).

## Project layout

```
bot/      bot code (Telegram, AI agent, Odoo data access)
evals/    evaluation set and scoring scripts        (phase 2)
logs/     local SQLite usage logs, not committed    (phase 1)
tests/    automated tests                           (phase 4)
docs/     guides, diagrams, screenshots
deploy/   VPS deployment: docker compose (Postgres + Odoo + bot)
```

## Roadmap

- [x] **Phase 0** – Working bot, project structure, secrets kept out of git
- [ ] **Phase 1** – Observability: log tokens, latency and tool calls per question; `/quota` command
- [ ] **Phase 2** – Evaluation: 40–60 Vietnamese questions with ground truth from Odoo; tool-choice and answer accuracy; compare 3–4 models
- [ ] **Phase 3** – Human-in-the-loop actions: AI proposes (e.g. create a task, draft a purchase order), user confirms in Telegram before anything is written
- [ ] **Phase 4** – Tests, Docker, deployment on a VPS, demo video

## Limitations

- Odoo stores loyalty points as a balance, and stock is read live; numbers are a quick summary, not accounting reports.
- Free LLM tiers are rate-limited and may use prompts to improve their products.
