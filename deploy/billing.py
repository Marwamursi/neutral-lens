"""Neutral Lens Pro, paid by bank transfer or by card (Stripe, second half of this file).

Bank transfer: the visitor transfers the price, then sends the transfer reference with /api/order.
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

import requests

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
        "card_price": os.getenv("CARD_PRICE_LABEL", "5 دولار في الشهر"),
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
        return None, "اكتب اسمك، ورقم تلفونك أو إيميلك، ورقم العملية زي ما ظاهر في الإشعار."
    # One transfer reference can only be used once.
    ref_key = f"ref:{reference.upper()}"
    if store.get(ref_key):
        return None, "رقم العملية دا اتسجل قبل كدا."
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
    if state == "approved" or (state == "none" and record.get("subscription")):
        state = "expired"  # paid before (bank or card), but the time has run out
    return {"pro": expires > now, "state": state, "expires": expires,
            "renewing": expires > now and last.get("status") == "pending",
            "card": bool(record.get("customer"))}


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


# ---- Card payments with Stripe (a monthly subscription that renews by itself) ----
# Stripe does not accept sellers from Sudan, so this runs in test mode (sk_test_ keys):
# the checkout looks and works like a real one, but only Stripe's test cards are charged.
# Switching to live is only a matter of live keys from a supported country.

STRIPE_API = "https://api.stripe.com/v1"


def stripe_enabled():
    return bool(os.getenv("STRIPE_SECRET_KEY") and os.getenv("STRIPE_PRICE_ID"))


def stripe_test_mode():
    return os.getenv("STRIPE_SECRET_KEY", "").startswith("sk_test_")


def stripe(method, path, data=None):
    response = requests.request(method, f"{STRIPE_API}/{path}", data=data,
                                auth=(os.getenv("STRIPE_SECRET_KEY", ""), ""), timeout=20)
    response.raise_for_status()
    return response.json()


def period_end(subscription):
    """When the paid month ends. Newer Stripe API versions keep it on the item."""
    items = (subscription.get("items") or {}).get("data") or [{}]
    return int(subscription.get("current_period_end") or items[0].get("current_period_end") or 0)


def checkout(site):
    """Start Stripe's hosted card page for the Pro plan. Returns its URL."""
    session = stripe("POST", "checkout/sessions", {
        "mode": "subscription",
        "line_items[0][price]": os.getenv("STRIPE_PRICE_ID"),
        "line_items[0][quantity]": 1,
        "success_url": f"{site}/?session_id={{CHECKOUT_SESSION_ID}}",
        "cancel_url": f"{site}/",
    })
    return session["url"]


def claim(session_id):
    """Swap a paid Checkout session for a Pro token. Asking twice gives a new token and
    switches the old one off, so a leaked return link cannot be reused quietly."""
    if not re.fullmatch(r"cs_[A-Za-z0-9_]{10,200}", session_id or ""):
        return None
    session = stripe("GET", f"checkout/sessions/{session_id}?expand[]=subscription")
    subscription = session.get("subscription") or {}  # a cancelled one must not give Pro again
    if (session.get("mode") != "subscription" or session.get("status") != "complete"
            or session.get("payment_status") not in ("paid", "no_payment_required")
            or subscription.get("status") not in ("active", "trialing")):
        return None
    old = store.get(f"session:{session_id}")
    if old:
        store.set(f"token:{old}", json.dumps({"expires": 0, "revoked": True}))
    token = "nl_" + secrets.token_urlsafe(24)
    store.set(f"token:{digest(token)}", json.dumps({
        "expires": period_end(subscription), "subscription": subscription["id"],
        "customer": session.get("customer")}))
    store.set(f"session:{session_id}", digest(token))
    store.set(f"stripe-sub:{subscription['id']}", digest(token))
    return token


def portal(token, site):
    """Stripe's page where a card subscriber cancels or changes their card."""
    record = _record(token)
    if not record or not record.get("customer"):
        return None
    return stripe("POST", "billing_portal/sessions",
                  {"customer": record["customer"], "return_url": f"{site}/"})["url"]


def verify_signature(payload, header, tolerance=300):
    """Check Stripe's Stripe-Signature header (HMAC-SHA256 of "timestamp.payload")."""
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    parts = [p.split("=", 1) for p in (header or "").split(",") if "=" in p]
    stamp = next((v for k, v in parts if k == "t"), "")
    signatures = [v for k, v in parts if k == "v1"]
    if not secret or not stamp.isdigit() or abs(time.time() - int(stamp)) > tolerance:
        return False
    expected = hmac.new(secret.encode(), f"{stamp}.".encode() + payload, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(expected, s) for s in signatures)


def handle_event(event):
    """Keep the token's end date in step with Stripe: renewals extend it, cancellation ends it."""
    if not event.get("type", "").startswith("customer.subscription."):
        return
    subscription = event["data"]["object"]
    token_hash = store.get(f"stripe-sub:{subscription['id']}")
    if not token_hash:
        return  # paid but not claimed yet; claim reads the dates from Stripe itself
    key = f"token:{token_hash}"
    record = json.loads(store.get(key) or "{}")
    if record.get("revoked"):
        return
    ended = event["type"] == "customer.subscription.deleted" or subscription.get("status") not in ("active", "trialing")
    record["expires"] = int(time.time()) if ended else period_end(subscription)
    store.set(key, json.dumps(record))
