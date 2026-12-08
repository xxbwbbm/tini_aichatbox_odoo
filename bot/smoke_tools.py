"""Run every read-only tool against the real Odoo and print a short result.

Usage (on the server):
    docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.web.yml exec bot python bot/smoke_tools.py
"""
import json
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _here)
# In Docker the variables come from env_file; locally read the project .env
for _p in (os.path.join(_here, ".env"), os.path.join(os.path.dirname(_here), ".env")):
    if os.path.exists(_p):
        for _line in open(_p, encoding="utf-8"):
            _line = _line.strip()
            if _line and not _line.startswith("#") and "=" in _line:
                _k, _v = _line.split("=", 1)
                os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))

import odoo_data as od  # noqa: E402

CHECKS = [
    ("list_orders (sale+pos, 7 ngày)", lambda: od.list_orders(limit=3)),
    ("list_orders purchase", lambda: od.list_orders(kind="purchase", limit=3)),
    ("list_orders mrp", lambda: od.list_orders(kind="mrp", limit=3)),
    ("refunds (30 ngày)", lambda: od.refunds(limit=3)),
    ("menu pos", lambda: od.menu(channel="pos", limit=3)),
    ("menu website", lambda: od.menu(channel="website", limit=3)),
    ("customer_info 'a'", lambda: od.customer_info("a", limit=2)),
]

ok = True
for title, fn in CHECKS:
    try:
        text = json.dumps(fn(), ensure_ascii=False, default=str)
        print(f"[OK]   {title}: {text[:300]}{'...' if len(text) > 300 else ''}")
    except Exception as e:  # report and keep going
        ok = False
        print(f"[FAIL] {title}: {type(e).__name__}: {e}")
sys.exit(0 if ok else 1)
