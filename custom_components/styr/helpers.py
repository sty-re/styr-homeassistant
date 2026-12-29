"""Small helpers shared by the Styr modules."""

from __future__ import annotations

from ipaddress import ip_address
from urllib.parse import urlparse


def normalize_url(raw_url: str) -> str | None:
    """Validate and normalize a Styr base URL."""
    try:
        parsed = urlparse(raw_url.strip())
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme not in ("http", "https")
        or not parsed.hostname
        or port == 0
        or parsed.username is not None
        or any(char.isspace() for char in parsed.netloc)
    ):
        return None
    # Styr lives at the root, but people copy the address of a page
    return f"{parsed.scheme}://{parsed.netloc}"


def is_loopback(url: str) -> bool:
    """Return whether an address only works on the machine it belongs to."""
    host = urlparse(url).hostname or ""
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return host == "localhost" or host.endswith(".localhost")
