"""Who is making this request? Used by rate limiting and budget tracking.

Authenticated callers are keyed by the verified JWT subject (never by a header
the client controls); everyone else by client IP. ``X-Forwarded-For`` is honoured
only when the direct peer is a configured trusted proxy (TRUSTED_PROXY_IPS), so a
caller cannot spoof an address to dodge limits, and callers behind a real load
balancer no longer all share the proxy's address.
"""
from __future__ import annotations

import ipaddress
from typing import List

from fastapi import Request

from ..config import live_setting


def _trusted_networks() -> List[ipaddress._BaseNetwork]:
    raw = str(live_setting("TRUSTED_PROXY_IPS") or "")
    nets = []
    for part in raw.split(","):
        part = part.strip()
        if not part or part == "*":
            continue
        try:
            nets.append(ipaddress.ip_network(part, strict=False))
        except ValueError:
            continue
    return nets


def _is_trusted(host: str, nets, trust_all: bool) -> bool:
    if trust_all:
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(ip in n for n in nets)


def client_ip(request: Request) -> str:
    peer = request.client.host if request.client else "anonymous"
    raw = str(live_setting("TRUSTED_PROXY_IPS") or "")
    trust_all = "*" in [p.strip() for p in raw.split(",")]
    nets = _trusted_networks()
    if not (trust_all or nets) or not _is_trusted(peer, nets, trust_all):
        return peer
    xff = request.headers.get("x-forwarded-for", "")
    hops = [h.strip() for h in xff.split(",") if h.strip()]
    # Walk right-to-left: the first hop that is not one of our proxies is the client.
    for hop in reversed(hops):
        if not _is_trusted(hop, nets, trust_all):
            return hop
    return hops[0] if hops else peer


def request_identity(request: Request) -> str:
    """Stable rate-limit key: ``user:<sub>`` for a valid bearer token, else ``ip:<addr>``."""
    cached = getattr(request.state, "rate_identity", None)
    if cached:
        return cached
    identity = None
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        from ..auth.jwt import verify_token

        payload = verify_token(auth[7:].strip())
        sub = payload.get("sub") if payload else None
        if sub:
            identity = f"user:{sub}"
            request.state.user_id = str(sub)
    if identity is None:
        identity = f"ip:{client_ip(request)}"
    request.state.rate_identity = identity
    return identity
