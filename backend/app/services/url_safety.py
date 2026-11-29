"""Outbound URL validation (SSRF defence) for user-supplied targets such as webhooks."""
from __future__ import annotations

import ipaddress
import socket
from typing import List
from urllib.parse import urlsplit

from ..config import live_setting


class UnsafeURLError(ValueError):
    """Raised when a URL must not be fetched by the server."""


def _ip_blocked(ip) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        return _ip_blocked(ip.ipv4_mapped)
    return bool(
        ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
        or ip.is_reserved or ip.is_unspecified
    )


def _resolve(host: str) -> List[str]:
    infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    return sorted({i[4][0] for i in infos})


def validate_outbound_url(url: str, *, resolve: bool = True, require_resolution: bool = False) -> str:
    """Return the URL or raise :class:`UnsafeURLError`.

    Only http(s) with a host is accepted; https is mandatory unless
    WEBHOOK_ALLOW_PRIVATE_URLS (local development) is set. Loopback, link-local
    (cloud metadata), private, reserved and multicast targets are refused,
    including hostnames that *resolve* to them.
    """
    url = (url or "").strip()
    if len(url) > 2048:
        raise UnsafeURLError("URL is too long")
    parts = urlsplit(url)
    allow_private = bool(live_setting("WEBHOOK_ALLOW_PRIVATE_URLS"))
    if parts.scheme not in ("https", "http"):
        raise UnsafeURLError("Only http(s) URLs are allowed")
    if parts.scheme == "http" and not allow_private:
        raise UnsafeURLError("Webhook URLs must use https")
    host = parts.hostname
    if not host:
        raise UnsafeURLError("URL has no host")
    if parts.username or parts.password:
        raise UnsafeURLError("Credentials in URLs are not allowed")
    if allow_private:
        return url

    lowered = host.lower().rstrip(".")
    if lowered == "localhost" or lowered.endswith((".localhost", ".local", ".internal")):
        raise UnsafeURLError("Target host is not allowed")
    try:
        literal = ipaddress.ip_address(lowered)
    except ValueError:
        literal = None
    if literal is not None:
        if _ip_blocked(literal):
            raise UnsafeURLError("Target address is not allowed")
        return url
    if resolve:
        try:
            addresses = _resolve(lowered)
        except OSError:
            if require_resolution:
                raise UnsafeURLError("Target host does not resolve")
            return url
        for addr in addresses:
            try:
                blocked = _ip_blocked(ipaddress.ip_address(addr))
            except ValueError:
                continue
            if blocked:
                raise UnsafeURLError("Target host resolves to a non-public address")
    return url
