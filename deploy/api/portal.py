import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
from web import pro_token, reply, site


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        """Open Stripe's page to cancel the card subscription or change the card."""
        try:
            url = billing.portal(pro_token(self), site(self)) if billing.stripe_enabled() else None
        except Exception as error:
            print(repr(error))
            url = None
        if not url:
            return reply(self, 400, {"error": "ما قدرنا نفتح صفحة إدارة الاشتراك."})
        return reply(self, 200, {"url": url})
