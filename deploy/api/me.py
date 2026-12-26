import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
from web import pro_token, reply


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        """What the page needs to draw the Pro box: bank details and this visitor's state."""
        s = billing.settings()
        data = {"payments": billing.enabled() or billing.stripe_enabled(), "contact": s["contact"],
                "bank_on": billing.enabled(), "card_on": billing.stripe_enabled(),
                "test_mode": billing.stripe_test_mode(), "card_price": s["card_price"], **billing.status(pro_token(self))}
        if data["bank_on"]:
            data.update(bank=s["bank"], account=s["account"], holder=s["holder"],
                        price=s["price"], days=s["days"])
        reply(self, 200, data)
