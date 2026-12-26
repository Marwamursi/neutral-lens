import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
from web import reply, site


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        """Send the visitor to Stripe's card page for the Pro plan."""
        if not billing.stripe_enabled():
            return reply(self, 503, {"error": "الدفع بالبطاقة ما مفعّل حالياً."})
        try:
            return reply(self, 200, {"url": billing.checkout(site(self))})
        except Exception as error:
            print(repr(error))
            return reply(self, 502, {"error": "ما قدرنا نفتح صفحة الدفع. جرب تاني."})
