import sys
import time
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import billing
import core
import store
from web import pro_token, read_json, reply

DAY = 86400


def take(visitor, limit):
    """Count one request for today. Returns False when today's limit is already used.
    With Upstash set, counts survive restarts; without it they live in memory."""
    key = f"used:{time.strftime('%Y-%m-%d', time.gmtime())}:{visitor}"
    if store.add(key, 1, DAY) > limit:
        store.add(key, -1, DAY)
        return False
    return True


def give_back(visitor):
    store.add(f"used:{time.strftime('%Y-%m-%d', time.gmtime())}:{visitor}", -1, DAY)


def run(request, action, name, limit=5, pro_limit=100):
    data = read_json(request)
    text = str(data.get("text", "")).strip()[:4000] if data else ""
    if not text:
        return reply(request, 400, {"error": "طلب غير صالح"})
    key = core.load_key()
    if not key:
        return reply(request, 500, {"error": "الخدمة غير مهيأة حالياً."})

    # A pending, expired or unknown token simply gets the free limits.
    token = pro_token(request)
    if token and billing.account(token):
        visitor, limit = "pro:" + billing.digest(token), pro_limit
    else:
        # Vercel sets this header itself, so a visitor cannot fake it.
        visitor = "ip:" + (request.headers.get("x-real-ip") or request.client_address[0])
    visitor = f"{name}:{visitor}"

    if not take(visitor, limit):
        extra = "" if limit == pro_limit else " يمكنك الاشتراك في Pro للحصول على حد أعلى."
        return reply(request, 429, {"error": f"لقد بلغت الحد اليومي المسموح ({limit}). يرجى المحاولة غداً.{extra}"})
    try:
        return reply(request, 200, action(text, key))
    except Exception as error:  # details go to the server log, not to visitors
        print(repr(error))
        give_back(visitor)  # a failed request does not count
        response = getattr(error, "response", None)
        if getattr(response, "status_code", None) == 429:
            if "per day" in response.text:
                service = {"analyse": "تحليل الصياغة", "verify": "التحقق من المصادر"}[name]
                return reply(request, 429, {"error": f"بلغت خدمة {service} حدها اليومي لجميع المستخدمين. يرجى المحاولة بعد بضع ساعات."})
            return reply(request, 429, {"error": "بلغت الخدمة حد الاستخدام العام. يرجى الانتظار دقيقة ثم المحاولة مجدداً."})
        return reply(request, 502, {"error": "حدث خطأ أو بلغت الخدمة حد الاستخدام. يرجى المحاولة بعد قليل."})


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        run(self, core.analyse, "analyse")
