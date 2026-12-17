import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyse import core, run


def check(text, key):
    answer, links = core.verify(text, key)
    return {"answer": answer, "links": links}


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        run(self, check, "verify", limit=3, pro_limit=50)
