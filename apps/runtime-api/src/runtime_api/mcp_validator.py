"""MCP endpoint validation (HTTPS + anti-SSRF) for Control Plane."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse


def validate_mcp_endpoint(url: str, *, allow_local_dev: bool = False) -> tuple[bool, str | None]:
    try:
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower().rstrip(".")
        _ = parsed.port
    except ValueError:
        return False, "Invalid MCP endpoint."
    if not host or parsed.username is not None or parsed.password is not None or parsed.fragment:
        return False, "Invalid MCP endpoint."
    local = host in {"localhost", "127.0.0.1", "::1"}
    if local and allow_local_dev and parsed.scheme in {"https", "http"}:
        return True, None
    if parsed.scheme != "https":
        return False, "MCP endpoints require HTTPS."
    if local or host.endswith(".localhost"):
        return False, "Loopback MCP endpoints are forbidden."
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        if not all(label and label.isascii() and label.replace("-", "").isalnum() for label in host.split(".")) or host.split(".")[-1].isdigit() or host.split(".")[-1].startswith("0x"):
            return False, "Invalid MCP hostname."
    else:
        if not ip.is_global or ip.is_multicast:
            return False, "Non-public MCP endpoints are forbidden."
    return True, None
