"""Signed HTTP client with retries and exponential backoff. Standard library only."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import urllib.error
import urllib.request


class BridgeError(RuntimeError):
    pass


def sign(secret: str, ts: str, body: str) -> str:
    return hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()


class BridgeClient:
    def __init__(self, url: str | None = None, secret: str | None = None, retries: int = 4, backoff: float = 1.5,
                 sleep=time.sleep, timeout: float = 30.0):
        self.url = url or os.environ.get("BRIDGE_URL", "")
        self.secret = secret or os.environ.get("BRIDGE_SECRET", "")
        if not self.url or not self.secret:
            raise BridgeError("BRIDGE_URL and BRIDGE_SECRET must be set (environment variables, never committed)")
        self.retries, self.backoff, self.sleep, self.timeout = retries, backoff, sleep, timeout
        self.requests = 0
        self.failures = 0

    def call(self, action: str, **payload) -> dict:
        body = json.dumps({"action": action, **payload}, separators=(",", ":"), default=str)
        last: Exception | None = None
        for attempt in range(self.retries):
            ts = str(int(time.time()))  # fresh timestamp on every attempt: a slow retry must not fall outside the replay window
            req = urllib.request.Request(self.url, data=body.encode(), method="POST", headers={
                "content-type": "application/json", "x-q90-timestamp": ts, "x-q90-signature": sign(self.secret, ts, body)})
            self.requests += 1
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    return json.loads(r.read().decode() or "{}")
            except urllib.error.HTTPError as e:
                detail = e.read().decode(errors="replace")[:300]
                if e.code in (400, 401, 403, 404, 422):  # the request itself is wrong: retrying cannot help
                    self.failures += 1
                    raise BridgeError(f"{action}: HTTP {e.code} {detail}") from e
                last = BridgeError(f"{action}: HTTP {e.code} {detail}")
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                last = BridgeError(f"{action}: {type(e).__name__}: {e}")
            if attempt < self.retries - 1:
                self.sleep(self.backoff ** attempt)
        self.failures += 1
        raise BridgeError(f"{action}: gave up after {self.retries} attempts ({last})")
