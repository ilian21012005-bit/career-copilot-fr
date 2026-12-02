"""SSRF-hardened public HTTP client package."""

from __future__ import annotations

from career_copilot.net.public_network import (
    NetworkPolicyError,
    connect_public,
    fetch,
    get_json,
    post_json,
    public_address,
    target,
)

__all__ = [
    "NetworkPolicyError",
    "connect_public",
    "fetch",
    "get_json",
    "post_json",
    "public_address",
    "target",
]
