"""Small HTTP helpers (stdlib only) with retries and gzip support."""

from __future__ import annotations

import email.utils
import gzip
import json
import time
import urllib.error
import urllib.request

USER_AGENT = "spikinglabs-cars-collector/0.1 (+https://github.com/spikinglabs/cars)"

RETRY_STATUS = (429, 500, 502, 503, 504)
# A 429 means "slow down": OCPDB limits bulk pages (limit or offset >= 500) per client and
# per minute, so a few seconds is not enough. Wait at least this long, more if asked.
RATE_LIMIT_WAIT = 30.0
MAX_WAIT = 180.0


def retry_after(exc: urllib.error.HTTPError) -> float | None:
    """Seconds asked for by a Retry-After header (number or HTTP date), if any."""
    value = exc.headers.get("Retry-After") if exc.headers is not None else None
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        when = email.utils.parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, when.timestamp() - time.time())


def get_bytes(
    url: str,
    *,
    timeout: float = 120,
    retries: int = 6,
    user_agent: str = USER_AGENT,
    sleep=time.sleep,
) -> bytes:
    """GET a URL and return the decoded body, retrying on network errors and 5xx/429.

    Backoff doubles from 2 s (capped at MAX_WAIT); a 429 waits at least
    RATE_LIMIT_WAIT seconds, or the server's Retry-After when it is longer.
    """
    delay = 2.0
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url, headers={"User-Agent": user_agent, "Accept-Encoding": "gzip"}
        )
        wait = delay
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                body = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                return body
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRY_STATUS or attempt == retries:
                raise
            if exc.code == 429:
                wait = max(delay, RATE_LIMIT_WAIT, retry_after(exc) or 0.0)
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == retries:
                raise
        sleep(min(wait, MAX_WAIT))
        delay = min(delay * 2, MAX_WAIT)
    raise RuntimeError("unreachable")


def get_json(url: str, **kwargs) -> dict:
    return json.loads(get_bytes(url, **kwargs))
