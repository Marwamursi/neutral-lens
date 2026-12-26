"""Helpers shared by the functions in api/."""
import json
import os


def reply(request, status, data):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    request.send_response(status)
    request.send_header("Content-Type", "application/json; charset=utf-8")
    request.send_header("Content-Length", str(len(body)))
    request.send_header("Cache-Control", "no-store")
    request.end_headers()
    request.wfile.write(body)


def read_body(request, limit=40000):
    """The raw request body, or None if it is missing or too big."""
    size = int(request.headers.get("Content-Length") or 0)
    if not 0 < size <= limit:
        return None
    return request.rfile.read(size)


def read_json(request, limit=40000):
    """The JSON object sent by the page, or None."""
    if (request.headers.get("Content-Type") or "").split(";")[0] != "application/json":
        return None
    body = read_body(request, limit)
    try:
        data = json.loads(body) if body else None
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


def pro_token(request):
    return (request.headers.get("X-Pro-Token") or "").strip()


def site(request):
    """Where Stripe should send the visitor back. SITE_URL wins when set."""
    if os.getenv("SITE_URL"):
        return os.getenv("SITE_URL").rstrip("/")
    proto = request.headers.get("x-forwarded-proto", "https")
    return f"{proto}://{request.headers.get('Host')}"
