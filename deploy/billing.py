"""Neutral Lens Pro, paid by bank transfer (Faisal Islamic Bank, or any bank set in Vercel).

Flow: the visitor transfers the price, then sends the transfer reference with /api/order.
They get a Pro token at once, but it stays "pending" until the owner checks the transfer
in the bank app and approves the order on /admin.html. Approval gives PRO_DAYS of Pro;
paying again with the same token adds the days on top.
Tokens are stored only as hashes, so a leaked database does not leak working tokens.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
import time

import store

DAY = 86400


def settings():
    return {
        "bank": os.getenv("BANK_NAME", "بنك فيصل الإسلامي السوداني"),
        "account": os.getenv("BANK_ACCOUNT", ""),
        "holder": os.getenv("BANK_ACCOUNT_NAME", ""),
        "price": os.getenv("PRO_PRICE_SDG", ""),
        "days": int(os.getenv("PRO_DAYS", "30")),
        "contact": os.getenv("CONTACT", ""),
    }


def enabled():
    s = settings()
    return bool(s["account"] and s["holder"] and s["price"] and os.getenv("ADMIN_PASSWORD"))


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def clean(value, limit):
    return re.sub(r"\s+", " ", str(value or "")).strip()[:limit]


def _record(token):
    if not token or not token.startswith("nl_") or len(token) > 100:
        return None
    raw = store.get(f"token:{digest(token)}")
    return json.loads(raw) if raw else None


def order(name, contact, reference, token=None):
    """Save a transfer for the owner to check. Returns (token, error)."""
    name, contact, reference = clean(name, 80), clean(contact, 80), clean(reference, 40)
    if len(name) < 2 or len(contact) < 5 or not re.fullmatch(r"[A-Za-z0-9\-]{4,40}", reference):
        return None, "يرجى إدخال الاسم، ورقم الهاتف أو البريد الإلكتروني، ورقم العملية كما يظهر في إشعار التحويل."
    # One transfer reference can only be used once.
    ref_key = f"ref:{reference.upper()}"
    if store.get(ref_key):
        return None, "رقم العملية هذا مسجل مسبقاً."
    record = _record(token) if token else None
    if not record:  # a new subscriber; a known token renews instead
        token = "nl_" + secrets.token_urlsafe(24)
        record = {"expires": 0}
    order_id = secrets.token_hex(8)
    store.set(f"order:{order_id}", json.dumps({
        "id": order_id, "name": name, "contact": contact, "reference": reference,
        "token": digest(token), "created": int(time.time()), "status": "pending"},
        ensure_ascii=False))
    store.set(ref_key, order_id)
    store.push("orders", order_id)
    record["order"] = order_id
    store.set(f"token:{digest(token)}", json.dumps(record))
    return token, None


def status(token):
    """What the page shows: active / pending / rejected / none, and the end date."""
    record = _record(token)
    if not record:
        return {"pro": False, "state": "none"}
    now, expires = time.time(), record.get("expires", 0)
    last = json.loads(store.get(f"order:{record.get('order')}") or "{}")
    state = "active" if expires > now else last.get("status", "none")
    if state == "approved":  # approved before, but the days have run out
        state = "expired"
    return {"pro": expires > now, "state": state, "expires": expires,
            "renewing": expires > now and last.get("status") == "pending"}


def account(token):
    """The token's record if its Pro days have not run out, else None."""
    record = _record(token)
    return record if record and record.get("expires", 0) > time.time() else None


def check_admin(password, visitor):
    """Compare the admin password; lock out a visitor after 5 wrong tries in 15 minutes."""
    key = f"admin-fail:{visitor}"
    if int(store.get(key) or 0) >= 5:
        return False
    expected = os.getenv("ADMIN_PASSWORD", "")
    if expected and hmac.compare_digest(password.encode(), expected.encode()):
        return True
    store.add(key, 1, 900)
    return False


def orders(count=100):
    found = (store.get(f"order:{i}") for i in store.first("orders", count))
    return [json.loads(raw) for raw in found if raw]


def decide(order_id, approve):
    """Approve (adds PRO_DAYS to the token) or reject a pending order."""
    raw = store.get(f"order:{order_id}")
    if not raw:
        return False
    item = json.loads(raw)
    if item["status"] != "pending":
        return False
    item["status"] = "approved" if approve else "rejected"
    item["decided"] = int(time.time())
    if approve:
        key = f"token:{item['token']}"
        record = json.loads(store.get(key) or "{}")
        start = max(time.time(), record.get("expires", 0))
        record["expires"] = int(start + settings()["days"] * DAY)
        store.set(key, json.dumps(record))
    store.set(f"order:{order_id}", json.dumps(item, ensure_ascii=False))
    return True
