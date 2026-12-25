"""Public-only HTTP transport: resolve DNS once, connect to numeric IP, validate hops."""

from __future__ import annotations

import functools
import http.client
import importlib
import ipaddress
import json
import socket
import ssl
import time
from typing import Any
from urllib.parse import parse_qsl, urljoin, urlsplit


class NetworkPolicyError(ValueError):
    """Raised when an outbound HTTP request violates SSRF or protocol policy."""


def public_address(value: str) -> bool:
    """Return True only when `value` is a globally routable, non-multicast IP."""
    address = ipaddress.ip_address(value)
    if address.version == 6:
        if address.ipv4_mapped:
            address = address.ipv4_mapped
        elif any(
            address in ipaddress.ip_network(net)
            for net in (
                "::/96",
                "::ffff:0:0/96",
                "::ffff:0:0:0/96",
                "64:ff9b::/96",
                "64:ff9b:1::/48",
                "2002::/16",
                "2001::/32",
            )
        ):
            return False
    return address.is_global and not address.is_multicast


def target(url: str) -> tuple[str, str, int, str]:
    """Validate and decompose an outbound public HTTP/HTTPS URL."""
    if not isinstance(url, str) or any(ord(c) <= 32 or ord(c) == 127 for c in url):
        raise NetworkPolicyError("URL invalide")
    try:
        parsed = urlsplit(url)
        raw_host = parsed.hostname
        raw_port = parsed.port
    except ValueError as exc:
        raise NetworkPolicyError("URL invalide") from exc
    if (
        parsed.scheme not in {"http", "https"}
        or not raw_host
        or parsed.username is not None
        or parsed.password is not None
    ):
        raise NetworkPolicyError("URL HTTP publique requise")
    stripped_host = raw_host.rstrip(".")
    if not stripped_host:
        raise NetworkPolicyError("Hôte invalide")
    try:
        host = stripped_host.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise NetworkPolicyError("Nom d'hôte IDNA invalide") from exc
    port = raw_port or (443 if parsed.scheme == "https" else 80)
    if (
        port not in {80, 443}
        or "%" in host
        or host in {"localhost", "localhost.localdomain"}
        or host.endswith((".local", ".localhost"))
    ):
        raise NetworkPolicyError("Destination interdite")
    try:
        address: ipaddress.IPv4Address | ipaddress.IPv6Address | None = ipaddress.ip_address(host)
    except ValueError:
        try:
            address = ipaddress.ip_address(socket.inet_aton(host))
        except OSError:
            address = None
    if address is not None and not public_address(str(address)):
        raise NetworkPolicyError("Adresse interne interdite")
    path = parsed.path or "/"
    if parsed.query:
        path += "?" + parsed.query
    return parsed.scheme, host, port, path


def connect_public(
    host: str,
    port: int,
    timeout: float = 15,
    *,
    allowed_ports: tuple[int, ...] = (80, 443),
) -> socket.socket:
    """Resolve DNS once, verify every returned IP is public, and connect to sockaddr."""
    if port not in allowed_ports:
        raise NetworkPolicyError("Port interdit")
    answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not answers or any(not public_address(str(item[4][0])) for item in answers):
        raise NetworkPolicyError("Résolution DNS interne interdite")
    deadline = time.monotonic() + max(0.5, float(timeout))
    error: OSError = OSError("Aucune connexion publique disponible")
    for family, socktype, protocol, _, address in answers:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Délai total dépassé lors de la connexion publique")
        connection = socket.socket(family, socktype, protocol)
        try:
            connection.settimeout(remaining)
            connection.connect(address)
            return connection
        except OSError as exc:
            error = exc
            connection.close()
    raise error


def _is_sensitive_request(method: str, headers: dict[str, str], url: str) -> bool:
    sensitive_names = (
        "authorization",
        "cookie",
        "secret",
        "password",
        "token",
        "api-key",
        "api_key",
        "apikey",
    )
    return (
        method == "POST"
        or any(any(m in str(k).lower() for m in sensitive_names) for k in headers)
        or any(
            any(m in k.lower() for m in (*sensitive_names, "app_key", "client_id"))
            for k, _ in parse_qsl(urlsplit(url).query, keep_blank_values=True)
        )
    )


def _read_bounded_body(
    response: http.client.HTTPResponse,
    connection: http.client.HTTPConnection,
    *,
    max_bytes: int,
    deadline: float,
) -> bytes:
    chunks: list[bytes] = []
    total_read = 0
    while True:
        rem = deadline - time.monotonic()
        if rem <= 0:
            raise TimeoutError("Délai total dépassé lors de la lecture HTTP")
        if connection.sock is not None:
            connection.sock.settimeout(rem)
        chunk = response.read(min(16384, max_bytes + 1 - total_read))
        if not chunk:
            break
        chunks.append(chunk)
        total_read += len(chunk)
        if total_read > max_bytes:
            raise NetworkPolicyError("Réponse trop volumineuse")
    return b"".join(chunks)


@functools.lru_cache(maxsize=1)
def _build_ssl_context() -> ssl.SSLContext:
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats().get("x509_ca", 0) == 0:
        try:
            certifi = importlib.import_module("certifi")
            ctx.load_verify_locations(cafile=certifi.where())
        except (ImportError, OSError):
            pass
    return ctx


def fetch(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 12,
    max_bytes: int = 4 * 1024 * 1024,
    include_final_url: bool = False,
    include_headers: bool = False,
    method: str = "GET",
    read_body: bool = True,
    body: bytes | None = None,
) -> Any:
    """Fetch a public HTTP/HTTPS URL with bounded body and SSRF-checked redirects."""
    method = method.upper()
    if method not in {"GET", "HEAD", "POST"}:
        raise NetworkPolicyError("Méthode HTTP interdite")
    current_body = body
    current_headers = dict(headers or {})
    sensitive_request = _is_sensitive_request(method, current_headers, url)
    deadline = time.monotonic() + max(0.5, float(timeout))

    for hop in range(6):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("Délai total dépassé pour la requête HTTP publique")
        scheme, host, port, path = target(url)
        if sensitive_request and scheme != "https":
            raise NetworkPolicyError("Requête sensible interdite hors HTTPS")
        conn_cls = http.client.HTTPSConnection if scheme == "https" else http.client.HTTPConnection
        connection = conn_cls(host, port, timeout=remaining)
        try:
            connection.sock = connect_public(host, port, remaining)
            if scheme == "https":
                connection.sock = _build_ssl_context().wrap_socket(
                    connection.sock, server_hostname=host
                )
            if current_body is None:
                connection.request(method, path, headers=current_headers)
            else:
                connection.request(method, path, body=current_body, headers=current_headers)
            response = connection.getresponse()
            location = response.getheader("Location")
            if response.status in {301, 302, 303, 307, 308} and location:
                if hop == 5:
                    raise NetworkPolicyError("Trop de redirections")
                next_url = urljoin(url, location)
                next_scheme, next_host, next_port, _ = target(next_url)
                if scheme == "https" and next_scheme != "https":
                    raise NetworkPolicyError("Redirection HTTPS vers HTTP interdite")
                if method == "POST" and response.status in {301, 302, 303}:
                    method = "GET"
                    current_body = None
                    current_headers = {
                        k: v
                        for k, v in current_headers.items()
                        if k.lower() not in {"content-type", "content-length"}
                    }
                if (scheme, host, port) != (next_scheme, next_host, next_port):
                    if current_body is not None or sensitive_request:
                        raise NetworkPolicyError(
                            "Redirection externe de requête sensible interdite"
                        )
                    safe_headers = {"accept", "accept-language", "user-agent"}
                    current_headers = {
                        k: v for k, v in current_headers.items() if k.lower() in safe_headers
                    }
                url = next_url
                continue
            payload = (
                _read_bounded_body(response, connection, max_bytes=max_bytes, deadline=deadline)
                if read_body and method != "HEAD"
                else b""
            )
            if include_headers:
                return (
                    response.status,
                    payload,
                    url,
                    {k.lower(): v for k, v in response.getheaders()},
                )
            if include_final_url:
                return response.status, payload, url
            return response.status, payload
        finally:
            connection.close()
    raise NetworkPolicyError("Trop de redirections")


def get_json(
    url: str,
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 12,
    max_bytes: int = 4 * 1024 * 1024,
) -> tuple[int, dict[str, Any] | list[Any] | None]:
    """Fetch and decode a public JSON endpoint cleanly."""
    merged = {"Accept": "application/json", **(headers or {})}
    status, payload = fetch(url, headers=merged, timeout=timeout, max_bytes=max_bytes)
    try:
        return status, json.loads(payload.decode("utf-8", errors="ignore"))
    except (ValueError, TypeError):
        return status, None


def post_json(
    url: str,
    payload: dict[str, Any] | list[Any],
    *,
    headers: dict[str, str] | None = None,
    timeout: float = 12,
    max_bytes: int = 4 * 1024 * 1024,
) -> tuple[int, dict[str, Any] | list[Any] | None]:
    """Send a bounded JSON POST to a validated public destination."""
    encoded = json.dumps(payload).encode("utf-8")
    merged = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        **(headers or {}),
    }
    status, raw = fetch(
        url,
        headers=merged,
        timeout=timeout,
        max_bytes=max_bytes,
        method="POST",
        body=encoded,
    )
    try:
        return status, json.loads(raw.decode("utf-8", errors="ignore"))
    except (ValueError, TypeError):
        return status, None
