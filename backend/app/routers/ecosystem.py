"""Ecosystem status: REAL live HTTP checks against the other four
projects' public URLs, cached for 60 seconds.

This is a genuine check (httpx GET, real status code + latency), NOT a
hardcoded green light. If a service is down, slow, or unreachable the
response says so — the UI shows "unreachable" instead of faking health.
ClientOps has no privileged connection to these services; it just reads
their public pages/health endpoints like any visitor would.

Networking note: the client is built with trust_env=False and an
explicit proxy taken from HTTPS_PROXY/HTTP_PROXY, verified against the
system CA store. That is deliberate: httpx's env parsing chokes on
bracketed IPv6 entries (e.g. "[::1]") in this VM's NO_PROXY list, and
the VM's egress proxy presents a CA that lives in the system store but
not in certifi. On Render there is no proxy env var, so this degrades
to a plain direct HTTPS check with normal verification.
"""
import os
import ssl
import time

import httpx
from fastapi import APIRouter

from ..config import ECOSYSTEM_CACHE_SECONDS, ECOSYSTEM_SERVICES, ECOSYSTEM_TIMEOUT_SECONDS

router = APIRouter(prefix="/api/ecosystem", tags=["ecosystem"])

_cache: dict = {"at": 0.0, "data": None}


def _client() -> httpx.Client:
    proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("HTTP_PROXY")
    return httpx.Client(
        trust_env=False,
        proxy=proxy,
        timeout=ECOSYSTEM_TIMEOUT_SECONDS,
        follow_redirects=True,
        verify=ssl.create_default_context(),
    )


@router.get("/status")
def ecosystem_status():
    now = time.time()
    if _cache["data"] is not None and now - _cache["at"] < ECOSYSTEM_CACHE_SECONDS:
        return _cache["data"]
    results = []
    with _client() as client:
        for name, url in ECOSYSTEM_SERVICES:
            started = time.perf_counter()
            try:
                resp = client.get(url)
                latency = round((time.perf_counter() - started) * 1000)
                ok = 200 <= resp.status_code < 400
                results.append({"name": name, "url": url, "ok": ok,
                                "status_code": resp.status_code, "latency_ms": latency,
                                "error": None})
            except Exception as exc:  # noqa: BLE001 - report, don't crash
                latency = round((time.perf_counter() - started) * 1000)
                results.append({"name": name, "url": url, "ok": False,
                                "status_code": None, "latency_ms": latency,
                                "error": f"{type(exc).__name__}: {exc}"[:200]})
    data = {"mode": "live-check",
            "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "healthy": sum(1 for r in results if r["ok"]),
            "total": len(results),
            "services": results,
            "note": ("Live HTTP checks from this server. A service shown as "
                     "unreachable could not be reached at check time — it is "
                     "not a demo value.")}
    _cache["at"] = now
    _cache["data"] = data
    return data
