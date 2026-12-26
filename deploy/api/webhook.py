import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
import json

from web import read_body, reply


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        """Stripe tells us when a card subscription renews, changes or ends."""
        payload = read_body(self, 1_000_000)
        if not payload or not billing.verify_signature(payload, self.headers.get("Stripe-Signature")):
            return reply(self, 400, {"error": "bad signature"})
        billing.handle_event(json.loads(payload))
        return reply(self, 200, {"received": True})
