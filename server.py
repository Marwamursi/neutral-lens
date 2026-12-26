"""Local web UI for Neutral Lens. Run: python server.py"""
import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import requests

import core

ROOT = Path(__file__).resolve().parent
PORT = 8000
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


class Handler(SimpleHTTPRequestHandler):
    def reply(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        # Only this page on this computer may use the API key.
        if (self.headers.get("Host") not in HOSTS
                or self.headers.get("Content-Type") != "application/json"):
            return self.reply(403, {"error": "forbidden"})
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 40000:
                raise ValueError
            text = str(json.loads(self.rfile.read(size))["text"]).strip()[:4000]
        except (ValueError, KeyError, TypeError):
            return self.reply(400, {"error": "طلب غير صالح"})
        key = core.load_key()
        if not text:
            return self.reply(400, {"error": "يرجى لصق نص الخبر أولاً."})
        if not key:
            return self.reply(500, {"error": "أضف GROQ_API_KEY إلى ملف .env"})
        try:
            if self.path == "/api/analyse":
                return self.reply(200, core.analyse(text, key))
            if self.path == "/api/verify":
                answer, links = core.verify(text, key)
                return self.reply(200, {"answer": answer, "links": links})
        except (requests.RequestException, ValueError, KeyError) as error:
            return self.reply(502, {"error": f"حدث خطأ: {error}"})
        return self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    import os
    os.chdir(ROOT)  # so core finds .env
    handler = partial(Handler, directory=str(ROOT / "web"))
    print(f"Neutral Lens: http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), handler).serve_forever()
