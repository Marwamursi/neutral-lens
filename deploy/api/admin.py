import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
from web import read_json, reply


def allowed(request):
    visitor = request.headers.get("x-real-ip") or request.client_address[0]
    return billing.check_admin(request.headers.get("X-Admin-Password") or "", visitor)


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        """The owner's list of transfers, newest first."""
        if not allowed(self):
            return reply(self, 401, {"error": "كلمة المرور غير صحيحة."})
        reply(self, 200, {"orders": billing.orders(), "settings": billing.settings()})

    def do_POST(self):
        """Approve or reject one transfer after checking it in the bank app."""
        if not allowed(self):
            return reply(self, 401, {"error": "كلمة المرور غير صحيحة."})
        data = read_json(self, 500) or {}
        done = billing.decide(str(data.get("order_id", "")), data.get("action") == "approve")
        if not done:
            return reply(self, 400, {"error": "هذا الطلب غير موجود أو سبق البت فيه."})
        reply(self, 200, {"ok": True})
