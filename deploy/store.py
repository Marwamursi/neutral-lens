"""Small key-value store: Upstash Redis on Vercel, memory when running locally.

Vercel restarts functions often, so anything kept in memory (daily counts, Pro tokens)
can be lost. Set UPSTASH_REDIS_REST_URL and UPSTASH_REDIS_REST_TOKEN to keep it.
"""
import os
import threading
import time

import requests

URL = os.getenv("UPSTASH_REDIS_REST_URL", "").rstrip("/")
TOKEN = os.getenv("UPSTASH_REDIS_REST_TOKEN", "")

memory = {}  # key -> (value, expires_at or None)
lock = threading.Lock()


def persistent():
    return bool(URL and TOKEN)


def command(*args):
    """Run one Redis command through Upstash's REST API."""
    response = requests.post(URL, json=[str(a) for a in args],
                             headers={"Authorization": f"Bearer {TOKEN}"}, timeout=10)
    response.raise_for_status()
    return response.json().get("result")


def _alive(key):
    value, expires = memory.get(key, (None, None))
    if expires is not None and expires < time.time():
        memory.pop(key, None)
        return None
    return value


def get(key):
    if persistent():
        return command("GET", key)
    with lock:
        return _alive(key)


def set(key, value, seconds=None):
    if persistent():
        return command("SET", key, value, *(["EX", seconds] if seconds else []))
    with lock:
        memory[key] = (str(value), time.time() + seconds if seconds else None)


def push(key, value):
    """Put value at the front of a list (newest first)."""
    if persistent():
        return command("LPUSH", key, value)
    with lock:
        items = memory.setdefault(key, ([], None))[0]
        items.insert(0, str(value))


def first(key, count):
    """The newest `count` items of a list."""
    if persistent():
        return command("LRANGE", key, 0, count - 1) or []
    with lock:
        return list(memory.get(key, ([], None))[0][:count])


def add(key, amount, seconds):
    """Add amount to a counter that expires after `seconds`. Returns the new value."""
    if persistent():
        value = int(command("INCRBY", key, amount))
        if value == amount:  # first use of this key: start its clock
            command("EXPIRE", key, seconds)
        return value
    with lock:
        value = int(_alive(key) or 0) + amount
        expires = memory.get(key, (None, None))[1] or time.time() + seconds
        memory[key] = (str(value), expires)
        return value
