import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
import store
from web import pro_token, read_json, reply


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        """The visitor says they transferred the money; the owner checks and approves it."""
        if not billing.enabled():
            return reply(self, 503, {"error": "الدفع غير متاح حالياً."})
        data = read_json(self, 2000)
        if not data:
            return reply(self, 400, {"error": "طلب غير صالح"})
        visitor = self.headers.get("x-real-ip") or self.client_address[0]
        if store.add(f"orders-from:{visitor}", 1, 86400) > 5:
            return reply(self, 429, {"error": "عدد كبير من الطلبات من هذا الجهاز. يرجى المحاولة غداً."})
        token, error = billing.order(data.get("name"), data.get("contact"),
                                     data.get("reference"), pro_token(self))
        if error:
            return reply(self, 400, {"error": error})
        return reply(self, 200, {"token": token})
