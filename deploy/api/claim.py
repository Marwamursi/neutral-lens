import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
from web import read_json, reply


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        """Back from Stripe: swap the paid session for a Pro token."""
        data = read_json(self, 1000) or {}
        try:
            token = billing.claim(str(data.get("session_id", "")))
        except Exception as error:
            print(repr(error))
            token = None
        if not token:
            return reply(self, 400, {"error": "ما قدرنا نأكد الدفع. لو اتخصم منك، تواصل معانا."})
        return reply(self, 200, {"token": token})
