"""MCP endpoint validation (HTTPS + anti-SSRF) for Control Plane."""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse


def validate_mcp_endpoint(url: str, *, allow_local_dev: bool = False) -> tuple[bool, str | None]:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False, "URL không hợp lệ."

    host = parsed.hostname.lower()
    is_local = host in {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme != "https" and not (allow_local_dev and is_local):
        return False, "Bắt buộc dùng HTTPS cho MCP endpoint trong môi trường production."

    if not allow_local_dev:
        if is_local:
            return False, "Không cho phép trỏ MCP endpoint tới loopback."
        try:
            ip = ipaddress.ip_address(host)
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
                return False, "Không cho phép trỏ MCP endpoint tới IP nội bộ / link-local."
        except ValueError:
            pass

    return True, None
