"""SSRF protection: URL validation and a connection layer that pins DNS results.

Every outgoing request goes through `safe_client`. Host names are resolved inside the
connection step, every returned address is checked, and the socket is opened to the checked
address itself. That leaves no gap for DNS rebinding between "check" and "connect".
"""

import asyncio
import ipaddress
import socket
from urllib.parse import urlsplit

import httpcore
import httpx

from app.config import get_settings


class BlockedURL(ValueError):
    """The URL or the address it resolves to is not allowed."""


BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")
BLOCKED_V6 = tuple(ipaddress.ip_network(n) for n in ("64:ff9b::/96", "64:ff9b:1::/48", "2002::/16", "2001::/32", "::/96"))


def is_public_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value.split("%")[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        elif any(ip in net for net in BLOCKED_V6):
            return False
    return ip.is_global and not (ip.is_multicast or ip.is_reserved or ip.is_loopback or ip.is_link_local or ip.is_unspecified)


def _exempt(host: str, port: int) -> bool:
    return f"{host}:{port}" in get_settings().private_targets


def check_url(url: str) -> str:
    """Static checks that need no network. Returns the URL, or raises BlockedURL."""
    if len(url) > 2048 or any(c in url for c in "\r\n\t\\ "):
        raise BlockedURL("URL is too long or contains spaces, backslashes or control characters")
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError as exc:
        raise BlockedURL("URL could not be parsed") from exc
    if parts.scheme.lower() not in ("http", "https"):
        raise BlockedURL("Only http and https URLs are allowed")
    if parts.username is not None or parts.password is not None:
        raise BlockedURL("URLs containing a user name or password are not allowed")
    host = (parts.hostname or "").lower().rstrip(".")
    if not host:
        raise BlockedURL("URL has no host name")
    port = port or (443 if parts.scheme.lower() == "https" else 80)
    if _exempt(host, port):
        return url
    if port not in get_settings().ports:
        raise BlockedURL(f"Port {port} is not in the allowed list")
    if host == "localhost" or host.endswith(BLOCKED_SUFFIXES):
        raise BlockedURL("Local and internal host names are not allowed")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return url
    if not is_public_ip(host):
        raise BlockedURL("Private, loopback, link-local and reserved addresses are not allowed")
    return url


async def resolve_safe(host: str, port: int) -> list[str]:
    """Resolve a host and require every answer to be a public address."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as exc:
        raise httpcore.ConnectError(f"DNS lookup failed for {host}") from exc
    addresses = list(dict.fromkeys(str(info[4][0]) for info in infos))
    if not addresses:
        raise httpcore.ConnectError(f"DNS lookup returned nothing for {host}")
    if not _exempt(host, port) and not all(is_public_ip(a) for a in addresses):
        raise BlockedURL(f"{host} resolves to a private or reserved address")
    return addresses


class GuardedBackend(httpcore.AsyncNetworkBackend):
    def __init__(self, inner: httpcore.AsyncNetworkBackend | None = None) -> None:
        self.inner = inner or httpcore.AnyIOBackend()

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        addresses = await resolve_safe(host, port)
        last: Exception | None = None
        for address in addresses[:4]:
            try:
                # TLS still verifies the certificate against the original host name.
                return await self.inner.connect_tcp(address, port, timeout, local_address, socket_options)
            except (httpcore.ConnectError, httpcore.ConnectTimeout) as exc:
                last = exc
        assert last is not None
        raise last

    async def connect_unix_socket(self, path, timeout=None, socket_options=None):
        raise BlockedURL("Unix sockets are not allowed")

    async def sleep(self, seconds: float) -> None:
        await self.inner.sleep(seconds)


def safe_client(timeout: float, user_agent: str) -> httpx.AsyncClient:
    """An httpx client with no proxies, no automatic redirects and guarded connections."""
    transport = httpx.AsyncHTTPTransport(trust_env=False, retries=0)
    transport._pool = httpcore.AsyncConnectionPool(
        ssl_context=httpx.create_ssl_context(), network_backend=GuardedBackend(), max_connections=20
    )
    return httpx.AsyncClient(
        transport=transport,
        trust_env=False,
        follow_redirects=False,
        timeout=httpx.Timeout(timeout),
        headers={"User-Agent": user_agent, "Accept-Encoding": "gzip, deflate", "Accept": "text/html,application/xml,*/*;q=0.8"},
    )
