"""Checks retries, and that only sources really opened are shown. Groq is faked. Run: python tests/test_core.py"""
import io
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
check("analysis and source check use separate models", core.MODEL != core.SEARCH_MODEL)
error, calls = attempt(reply(400), reply(400), reply(400))
check("gives up after 3 tries", isinstance(error, requests.HTTPError) and calls == 3)
error, calls = attempt(reply(429))
check("usage limit: not tried again", error.response.status_code == 429 and calls == 1)
kept = "هاجم جيش الفلول مواقع مليشيا الدعم السريع."
fixed = core.add_loaded_words({"items": [], "neutral_version": kept}, kept)["neutral_version"]
check("labels for both sides are replaced", fixed == "هاجم الجيش مواقع قوات الدعم السريع.")
for before, after in (("واصل جيش الفلول ومليشيا الدعم السريع القتال.", "واصل الجيش وقوات الدعم السريع القتال."),
                      ("واصلت مليشيا الدعم السريع وجيش الكيزان القتال.", "واصلت قوات الدعم السريع والجيش القتال."),
                      ("تبع لمليشيا الدعم السريع ولم يتبع لجيش الفلول.", "تبع لقوات الدعم السريع ولم يتبع للجيش.")):
    fixed = core.add_loaded_words({"items": [], "neutral_version": before}, before)["neutral_version"]
    check("labels with a joined prefix are replaced for both sides", fixed == after)
# Source check: only pages the search tool opened may be shown
def opened(step, url, content="x" * 400):
    return {"index": step, "name": "browser.open", "type": "browser.open",
            "search_results": {"results": [{"url": url, "content": content}]}}


BBC, UN = "https://www.bbc.com/arabic/middleeast-1", "https://news.un.org/ar/story/2"
GONE, BLOCKED = "https://www.aljazeera.net/news/gone", "https://www.reuters.com/world/3"
FAKE, FOUND, BLOG = "https://sudantribune.com/article-123456", "https://apnews.com/article/4", "https://blog.example/5"
UNREAD = "https://www.dabangasudan.org/6"
tools = [{"index": 0, "name": "browser.search", "type": "browser_search",
          "search_results": {"results": [{"url": FOUND, "content": ""}]}},
         opened(1, BBC), opened(2, UN), opened(3, GONE), opened(4, BLOCKED), opened(5, BLOG), opened(6, UNREAD, "")]


def visit(url, **kwargs):
    response = requests.Response()
    response.status_code = {GONE: 404, BLOCKED: 403}.get(url, 200)
    response.raw = io.BytesIO()
    return response


def verify(content, tools):
    answer = requests.Response()
    answer.status_code = 200
    answer._content = json.dumps({"choices": [{"message": {"content": content, "executed_tools": tools}}]}).encode()
    core.requests.post, core.requests.get = (lambda *a, **k: answer), visit
    return core.verify("خبر", "key")


text = "مؤيد. بدأت الأحداث يوم السبت【2†L1-L3】.\n\n**المصادر:**\n" + "\n".join(
    f"- {u} (بيان رسمي منشور على موقع الجهة نفسها)" for u in (BBC.replace("www.", "") + "/", GONE, BLOCKED, FAKE, FOUND, BLOG, UNREAD))
answer, links = verify(text, tools)
check("sources: opened pages kept, invented, dead, unread and unlisted dropped", links == [BBC, UN, BLOCKED])
check("answer: no links or source list left in the text", answer == "مؤيد. بدأت الأحداث يوم السبت.")
check("nothing opened: no links", verify(text, tools[:1])[1] == [])
check("one site only: warning", verify("مؤيد. " + BBC, tools)[0].startswith("تنبيه"))
PRESS = "https://press.un.org/en/7"
answer, links = verify(f"مؤيد. {UN} {PRESS}", tools + [opened(7, PRESS)])
check("two pages of one organisation still count as one site", links == [UN, PRESS] and answer.startswith("تنبيه"))
check("both copies of core.py match", (ROOT / "core.py").read_text("utf-8") == (ROOT / "deploy/core.py").read_text("utf-8"))

print(f"\n{len(failed)} failed" if failed else "\nAll passed")
sys.exit(bool(failed))
