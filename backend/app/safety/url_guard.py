from __future__ import annotations

import ipaddress
import re
import socket
from urllib.parse import urlparse, urlunparse


class UnsafeUrlError(RuntimeError):
    """Raised when a URL fails protocol, hostname, or SSRF IP validation."""


_ARXIV_ABS_RE = re.compile(r"^/abs/([0-9]{4}\.[0-9]{4,5}(?:v\d+)?|[a-z\-]+/\d{7})$", re.IGNORECASE)
_BLOCKED_HOSTNAMES = {"localhost", "metadata.google.internal", "metadata"}


def canonicalize_paper_url(raw_url: str) -> str:
    """Convert common abstract links (e.g., arXiv /abs/...) into direct PDF URLs."""
    parsed = urlparse(raw_url.strip())
    if parsed.netloc.lower() in {"arxiv.org", "www.arxiv.org"}:
        match = _ARXIV_ABS_RE.match(parsed.path)
        if match:
            paper_id = match.group(1)
            return urlunparse(("https", "arxiv.org", f"/pdf/{paper_id}.pdf", "", "", ""))
    return raw_url.strip()


def _is_forbidden_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return (
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_multicast
        or ip_obj.is_reserved
        or ip_obj.is_unspecified
    )


def validate_external_url(raw_url: str, resolve_dns: bool = True) -> str:
    """Validate an external paper URL against SSRF and unsafe schemes."""
    candidate = canonicalize_paper_url(raw_url)
    parsed = urlparse(candidate)

    if parsed.scheme not in {"http", "https"}:
        raise UnsafeUrlError(f"Unsupported URL scheme '{parsed.scheme}'. Only http and https are allowed.")

    hostname = (parsed.hostname or "").strip().lower()
    if not hostname:
        raise UnsafeUrlError("URL must contain a valid hostname.")

    if hostname in _BLOCKED_HOSTNAMES or hostname.endswith(".local") or hostname.endswith(".internal"):
        raise UnsafeUrlError(f"Blocked internal hostname: {hostname}")

    # Direct IP literal check
    ip_literal: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        ip_literal = ipaddress.ip_address(hostname)
    except ValueError:
        ip_literal = None

    if ip_literal is not None:
        if _is_forbidden_ip(ip_literal) or not ip_literal.is_global:
            raise UnsafeUrlError(f"Blocked private or reserved IP address: {hostname}")
        return candidate

    if resolve_dns:
        try:
            addr_info = socket.getaddrinfo(hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise UnsafeUrlError(f"Could not resolve hostname '{hostname}': {exc}") from exc

        for entry in addr_info:
            ip_str = entry[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if _is_forbidden_ip(ip_obj) or not ip_obj.is_global:
                raise UnsafeUrlError(f"Hostname '{hostname}' resolves to blocked IP range ({ip_str}).")

    return candidate

