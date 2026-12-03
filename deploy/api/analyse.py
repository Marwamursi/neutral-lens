import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core

# Daily limit per visitor (by IP). Kept in memory: it resets when Vercel restarts
# or redeploys the function, so it slows heavy use but is not a strict guarantee.
used = {}
lock = threading.Lock()


def take(visitor, limit):
    """Count one request. Returns False when today's limit is already used."""
    today = time.strftime("%Y-%m-%d", time.gmtime())
    with lock:
        day, count = used.get(visitor, (today, 0))
        if day != today:
            count = 0
        if count >= limit:
            return False
        used[visitor] = (today, count + 1)
        return True


def give_back(visitor):
    with lock:
        day, count = used[visitor]
        used[visitor] = (day, max(count - 1, 0))


def run(request, action, limit=5):
    def reply(status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        request.send_response(status)
        request.send_header("Content-Type", "application/json; charset=utf-8")
        request.send_header("Content-Length", str(len(body)))
        request.end_headers()
        request.wfile.write(body)

    try:
        size = int(request.headers.get("Content-Length", 0))
        if request.headers.get("Content-Type") != "application/json" or not 0 < size <= 40000:
            raise ValueError
        text = str(json.loads(request.rfile.read(size))["text"]).strip()[:4000]
        if not text:
            raise ValueError
    except (ValueError, KeyError, TypeError):
        return reply(400, {"error": "طلب غير صالح"})
    key = core.load_key()
    if not key:
        return reply(500, {"error": "الخدمة ما مجهزة"})
    # Vercel sets this header itself, so a visitor cannot fake it.
    visitor = request.headers.get("x-real-ip") or request.client_address[0]
    if not take(visitor, limit):
        return reply(429, {"error": f"وصلت حدك اليومي ({limit} طلبات). جرب بكرة."})
    try:
        return reply(200, action(text, key))
    except Exception as error:  # details go to the server log, not to visitors
        print(repr(error))
        give_back(visitor)  # a failed request does not count
        if getattr(getattr(error, "response", None), "status_code", None) == 429:
            return reply(429, {"error": "وصلنا حد الاستخدام العام. انتظر دقيقة وجرب تاني."})
        return reply(502, {"error": "حصل خطأ أو وصلنا حد الاستخدام. جرب بعد شوية."})


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        run(self, core.analyse)
