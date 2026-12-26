"""Checks that a bad model reply is tried again. Groq is faked. Run: python tests/test_core.py"""
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy"))
import core

TEXT = "شنّت القوات حملة شرسة على المدينة."
GOOD = {"items": [{"phrase": "حملة شرسة", "type": "loaded", "reason": "وصف سلبي"},
                  {"phrase": "عبارة غير موجودة", "type": "loaded", "reason": "x"}],
        "neutral_version": "شنّت القوات حملة على المدينة."}
failed = []


def reply(status, content=""):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
    return response


def attempt(*replies):
    """Run one analysis against scripted replies. Returns (result or error, calls made)."""
    calls = []

    def post(*args, **kwargs):
        calls.append(kwargs)
        answer = replies[len(calls) - 1]
        if isinstance(answer, Exception):
            raise answer
        return answer

    core.requests.post = post
    try:
        return core.analyse(TEXT, "key"), len(calls)
    except Exception as error:
        return error, len(calls)


def check(label, ok):
    print(("PASS " if ok else "FAIL ") + label)
    if not ok:
        failed.append(label)


good = reply(200, json.dumps(GOOD))
result, calls = attempt(good)
check("good reply: one call", calls == 1 and result["neutral_version"] == GOOD["neutral_version"])
check("phrases not in the text are dropped", [i["phrase"] for i in result["items"]] == ["حملة شرسة"])
check("refused JSON (400): tried again", attempt(reply(400), good)[1] == 2)
check("empty reply: tried again", attempt(reply(200, ""), good)[1] == 2)
check("empty rewrite: tried again", attempt(reply(200, '{"items": [], "neutral_version": ""}'), good)[1] == 2)
check("timeout, then server error: tried again", attempt(requests.Timeout(), reply(500), good)[1] == 3)
error, calls = attempt(reply(400), reply(400), reply(400))
check("gives up after 3 tries", isinstance(error, requests.HTTPError) and calls == 3)
error, calls = attempt(reply(429))
check("usage limit: not tried again", error.response.status_code == 429 and calls == 1)
check("both copies of core.py match", (ROOT / "core.py").read_text("utf-8") == (ROOT / "deploy/core.py").read_text("utf-8"))

print(f"\n{len(failed)} failed" if failed else "\nAll passed")
sys.exit(bool(failed))
