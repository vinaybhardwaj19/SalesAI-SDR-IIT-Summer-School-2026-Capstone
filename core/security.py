"""Security utilities: proxy-safe IP extraction, rate limiting, API-key auth, and SSRF guard."""
from __future__ import annotations

import hmac
import ipaddress
import math
import os
import socket
import threading
import time
from collections import OrderedDict
from urllib.parse import urlparse

from fastapi import HTTPException, Request


def extract_client_ip(request: Request) -> str:
    """Extract client IP using the first X-Forwarded-For hop behind a reverse proxy."""
    xff = (request.headers.get("x-forwarded-for") or "").strip()
    if xff:
        first_hop = xff.split(",")[0].strip()
        if first_hop:
            return first_hop
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class SlidingWindowRateLimiter:
    """Thread-safe, bounded per-IP sliding-window rate limiter."""

    def __init__(self, max_requests: int = 15, window_sec: int = 60, max_keys: int = 5000):
        self.max_requests = max(1, int(max_requests))
        self.window_sec = max(1, int(window_sec))
        self.max_keys = max(1, int(max_keys))
        self._lock = threading.Lock()
        self._buckets: OrderedDict[str, list[float]] = OrderedDict()

    def check(self, client_key: str) -> None:
        """Record a request for client_key or raise HTTP 429 with Retry-After header."""
        key = (client_key or "unknown").strip() or "unknown"
        now = time.monotonic()
        cutoff = now - self.window_sec

        with self._lock:
            timestamps = [t for t in self._buckets.get(key, []) if t > cutoff]
            if len(timestamps) >= self.max_requests:
                oldest = timestamps[0]
                retry_after = max(1, math.ceil(self.window_sec - (now - oldest)))
                self._buckets[key] = timestamps
                self._buckets.move_to_end(key)
                raise HTTPException(
                    status_code=429,
                    detail=f"Rate limit exceeded. Retry after {retry_after}s.",
                    headers={"Retry-After": str(retry_after)},
                )

            timestamps.append(now)
            self._buckets[key] = timestamps
            self._buckets.move_to_end(key)
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)


def _default_llm_limit() -> int:
    try:
        return max(1, int(os.getenv("RATE_LIMIT_LLM_PER_MIN", "15")))
    except ValueError:
        return 15


llm_rate_limiter = SlidingWindowRateLimiter(max_requests=_default_llm_limit(), window_sec=60)


def require_api_key(request: Request) -> None:
    """Enforce SALESAI_API_KEY via constant-time comparison when configured."""
    expected = (os.getenv("SALESAI_API_KEY") or "").strip()
    if not expected:
        return

    provided = (request.headers.get("x-api-key") or "").strip()
    if not provided:
        auth_header = (request.headers.get("authorization") or "").strip()
        if auth_header.lower().startswith("bearer "):
            provided = auth_header[7:].strip()

    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


def validate_public_http_url(raw_url: str) -> str:
    """Validate that a URL is HTTP(S) and resolves strictly to public, routable IP addresses."""
    candidate = (raw_url or "").strip()
    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only http:// and https:// URLs with a valid hostname are permitted.")

    host = parsed.hostname.lower().rstrip(".")
    if (
        host in ("localhost", "localhost.localdomain")
        or host.endswith(".local")
        or host.endswith(".internal")
    ):
        raise ValueError(f"Blocked internal hostname: {host}")

    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    try:
        addr_infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except OSError as exc:
        raise ValueError(f"Could not resolve hostname '{host}': {exc}") from exc

    if not addr_infos:
        raise ValueError(f"Hostname '{host}' resolved to zero addresses.")

    for _, _, _, _, sockaddr in addr_infos:
        ip_str = sockaddr[0].split("%")[0]
        ip = ipaddress.ip_address(ip_str)
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            raise ValueError(f"Blocked non-public IP address: {ip}")

    return candidate
