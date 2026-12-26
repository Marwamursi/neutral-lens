"""Checks both payment methods with Stripe and Groq faked. Run: python tests/test_payments.py"""
import hashlib
import hmac
import importlib
import io
import json
import os
import sys
import time
from pathlib import Path

DEPLOY = Path(__file__).resolve().parent.parent / "deploy"
sys.path[:0] = [str(DEPLOY), str(DEPLOY / "api")]
for name in ("UPSTASH_REDIS_REST_URL", "UPSTASH_REDIS_REST_TOKEN"):
    os.environ.pop(name, None)  # never touch the real database
os.environ.update(GROQ_API_KEY="g", BANK_ACCOUNT="1234567", BANK_ACCOUNT_NAME="Test Holder",
                  PRO_PRICE_SDG="15000", PRO_DAYS="30", ADMIN_PASSWORD="test-admin", CONTACT="a@example.test",
                  STRIPE_SECRET_KEY="sk_test_x", STRIPE_PRICE_ID="price_x",
                  STRIPE_WEBHOOK_SECRET="whsec_x", SITE_URL="https://nl.test")

import billing
import core

core.analyse = lambda text, key: {"items": [], "neutral_version": text}
core.verify = lambda text, key: ("ok", [])
NAMES = ("analyse", "verify", "me", "order", "admin", "checkout", "claim", "portal", "webhook")
api = {n: importlib.import_module(n).handler for n in NAMES}
ADMIN = {"X-Admin-Password": "test-admin"}
DAY = 86400
failed = []


class Request:
    def __init__(self, body, headers, ip):
        self.headers = {"Content-Length": str(len(body)), "Content-Type": "application/json",
                        "x-real-ip": ip, **headers}
        self.rfile, self.wfile, self.client_address = io.BytesIO(body), io.BytesIO(), (ip, 0)

    def send_response(self, status):
        self.status = status

    def send_header(self, *args):
        pass

    def end_headers(self):
        pass


def call(name, data=None, method="POST", raw=None, headers=None, ip="1.1.1.1"):
    body = raw if raw is not None else json.dumps(data or {}).encode()
    request = Request(body, headers or {}, ip)
    getattr(api[name], "do_" + method)(request)
    return request.status, json.loads(request.wfile.getvalue())


def me(headers=None):
    return call("me", method="GET", headers=headers)[1]


def pro(token):
    return {"X-Pro-Token": token}


def check(label, ok):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failed.append(label)


def newest_order():
    return call("admin", method="GET", headers=ADMIN)[1]["orders"][0]["id"]


# Free limits
check("free: 5 analyses, then 429", [call("analyse", {"text": "x"})[0] for _ in range(6)] == [200] * 5 + [429])
check("free: 3 source checks, then 429", [call("verify", {"text": "x"})[0] for _ in range(4)] == [200] * 3 + [429])
check("empty text refused", call("analyse", {"text": " "})[0] == 400)

# Bank transfer
ALI = {"name": "Ali", "contact": "0912345678"}
check("order: bad reference refused", call("order", {**ALI, "reference": "<b>"})[0] == 400)
status, data = call("order", {**ALI, "reference": "TX-1001"})
bank = pro(data["token"])
check("order: pending, not Pro yet", me(bank)["state"] == "pending" and not me(bank)["pro"])
check("order: same reference refused", call("order", {**ALI, "reference": "tx-1001"}, ip="2.2.2.2")[0] == 400)
check("token stored only as a hash", data["token"] not in str(billing.store.memory))
check("admin: wrong password refused", call("admin", method="GET", headers={"X-Admin-Password": "no"}, ip="9.9.9.9")[0] == 401)
order_id = newest_order()
check("admin: approve", call("admin", {"order_id": order_id, "action": "approve"}, headers=ADMIN)[0] == 200)
check("admin: cannot decide twice", call("admin", {"order_id": order_id, "action": "reject"}, headers=ADMIN)[0] == 400)
check("approved: Pro for 30 days", me(bank)["pro"] and abs(me(bank)["expires"] - time.time() - 30 * DAY) < 60)
check("Pro: passes the free limit", [call("analyse", {"text": "x"}, headers=bank)[0] for _ in range(7)] == [200] * 7)
call("order", {**ALI, "reference": "TX-1002"}, headers=bank)
check("renewal: still Pro while pending", me(bank)["pro"] and me(bank)["renewing"])
call("admin", {"order_id": newest_order(), "action": "approve"}, headers=ADMIN)
check("renewal: adds 30 days", abs(me(bank)["expires"] - time.time() - 60 * DAY) < 60)
eve = pro(call("order", {**ALI, "reference": "FAKE123"}, ip="3.3.3.3")[1]["token"])
call("admin", {"order_id": newest_order(), "action": "reject"}, headers=ADMIN)
check("rejected: not Pro", me(eve)["state"] == "rejected" and not me(eve)["pro"])
for _ in range(5):
    call("admin", method="GET", headers={"X-Admin-Password": "no"}, ip="7.7.7.7")
check("admin: locked after 5 wrong tries", call("admin", method="GET", headers=ADMIN, ip="7.7.7.7")[0] == 401)
check("orders: 5 per visitor per day",
      [call("order", {**ALI, "reference": f"SPAM{i}"}, ip="5.5.5.5")[0] for i in range(6)] == [200] * 5 + [429])

# Card (Stripe)
END = int(time.time()) + 30 * DAY
subscription = {"id": "sub_1", "status": "active", "items": {"data": [{"current_period_end": END}]}}
PAID, OPEN = "cs_test_paid000001", "cs_test_open000001"
sessions = {PAID: {"mode": "subscription", "status": "complete", "payment_status": "paid",
                   "customer": "cus_1", "subscription": subscription},
            OPEN: {"mode": "subscription", "status": "open", "payment_status": "unpaid", "subscription": None}}
sent = []


def fake_stripe(method, path, data=None):
    sent.append(data)
    if path == "checkout/sessions":
        return {"url": "https://checkout.test/x"}
    if path == "billing_portal/sessions":
        return {"url": "https://portal.test/" + data["customer"]}
    return sessions[path.split("/")[2].split("?")[0]]


billing.stripe = fake_stripe


def webhook(kind, data, secret="whsec_x", stamp=None):
    body = json.dumps({"type": "customer.subscription." + kind, "data": {"object": data}}).encode()
    stamp = str(stamp or int(time.time()))
    signature = hmac.new(secret.encode(), f"{stamp}.".encode() + body, hashlib.sha256).hexdigest()
    return call("webhook", raw=body, headers={"Stripe-Signature": f"t={stamp},v1={signature}"})[0]


check("page: both methods on, test mode shown", me()["card_on"] and me()["bank_on"] and me()["test_mode"])
check("checkout: opens Stripe", call("checkout")[1]["url"] == "https://checkout.test/x")
check("checkout: returns to the site", sent[-1]["success_url"] == "https://nl.test/?session_id={CHECKOUT_SESSION_ID}")
check("claim: unpaid refused", call("claim", {"session_id": OPEN})[0] == 400)
check("claim: junk refused", call("claim", {"session_id": "../x"})[0] == 400)
first = pro(call("claim", {"session_id": PAID})[1]["token"])
check("claim: Pro until Stripe's date", me(first)["pro"] and me(first)["expires"] == END and me(first)["card"])
card = pro(call("claim", {"session_id": PAID})[1]["token"])
check("claim again: old token off, new on", not me(first)["pro"] and me(card)["pro"])
check("portal: card subscriber only", call("portal", headers=card)[0] == 200 and call("portal", headers=bank)[0] == 400)
renewed = {**subscription, "items": {"data": [{"current_period_end": END + 30 * DAY}]}}
check("webhook: forged refused", webhook("updated", renewed, secret="bad") == 400)
check("webhook: old message refused", webhook("updated", renewed, stamp=int(time.time()) - 1000) == 400)
check("webhook: renewal moves the date", webhook("updated", renewed) == 200 and me(card)["expires"] == END + 30 * DAY)
webhook("deleted", {**subscription, "status": "canceled"})
check("cancelled: Pro ends", not me(card)["pro"] and me(card)["state"] == "expired")
subscription["status"] = "canceled"
check("cancelled: old link gives nothing", call("claim", {"session_id": PAID})[0] == 400)

# Nothing configured
del os.environ["STRIPE_SECRET_KEY"], os.environ["BANK_ACCOUNT"]
check("no settings: payments hidden", not me()["payments"] and call("checkout")[0] == 503)

print(f"\n{len(failed)} failed" if failed else "\nAll passed")
sys.exit(bool(failed))
