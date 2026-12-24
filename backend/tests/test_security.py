import gzip

import httpcore
import httpx
import pytest

from app.crawler.fetcher import fetch
from app.security import netguard
from app.security.netguard import BlockedURL, GuardedBackend, check_url, is_public_ip, safe_client


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/",
        "gopher://example.com/",
        "javascript:alert(1)",
        "http://localhost/",
        "http://LOCALHOST./",
        "http://api.localhost/",
        "http://printer.local/",
        "http://127.0.0.1/",
        "http://127.1.2.3/",
        "http://[::1]/",
        "http://0.0.0.0/",
        "http://10.0.0.5/",
        "http://172.16.0.1/",
        "http://192.168.1.1/",
        "http://100.64.0.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://[fe80::1]/",
        "http://[fd00::1]/",
        "http://[::ffff:127.0.0.1]/",
        "http://[64:ff9b::7f00:1]/",
        "http://[2002:7f00:1::]/",
        "http://224.0.0.1/",
        "http://240.0.0.1/",
        "http://192.0.2.1/",
        "http://user:pass@example.com/",
        "http://user@example.com/",
        "http://example.com:22/",
        "http://example.com:6379/",
        "http://example.com:99999/",
        "http://example.com/a b",
        "http://example.com\\@127.0.0.1/",
        "http:///nohost",
    ],
)
def test_blocked_urls(url):
    with pytest.raises(BlockedURL):
        check_url(url)


@pytest.mark.parametrize("url", ["http://example.com/", "https://example.com:443/a?b=1", "http://93.184.216.34/"])
def test_allowed_urls(url):
    assert check_url(url) == url


@pytest.mark.parametrize(
    "address,public",
    [
        ("8.8.8.8", True),
        ("2606:4700::1111", True),
        ("127.0.0.1", False),
        ("::", False),
        ("fe80::1%eth0", False),
        ("not-an-ip", False),
    ],
)
def test_public_ip(address, public):
    assert is_public_ip(address) is public


def fake_dns(monkeypatch, *answers):
    """Make getaddrinfo return each answer list in turn (the last one repeats)."""
    import asyncio

    calls = list(answers)

    async def getaddrinfo(_loop, host, port, **_kw):
        ips = calls.pop(0) if len(calls) > 1 else calls[0]
        return [(2, 1, 6, "", (ip, port)) for ip in ips]

    monkeypatch.setattr(asyncio.BaseEventLoop, "getaddrinfo", getaddrinfo)


class RecordingBackend(httpcore.AsyncNetworkBackend):
    def __init__(self):
        self.connected = []

    async def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        self.connected.append(host)
        raise httpcore.ConnectError("test stops here")


@pytest.mark.parametrize("answers", [["127.0.0.1"], ["93.184.216.34", "10.0.0.1"], ["::1"]])
async def test_host_resolving_to_private_address_is_never_connected(monkeypatch, answers):
    fake_dns(monkeypatch, answers)
    inner = RecordingBackend()
    with pytest.raises(BlockedURL):
        await GuardedBackend(inner).connect_tcp("evil.example", 80)
    assert inner.connected == []


async def test_connection_goes_to_the_checked_address_and_rebinding_is_caught(monkeypatch):
    fake_dns(monkeypatch, ["93.184.216.34"], ["127.0.0.1"])
    inner = RecordingBackend()
    backend = GuardedBackend(inner)
    with pytest.raises(httpcore.ConnectError):
        await backend.connect_tcp("rebind.example", 80)
    assert inner.connected == ["93.184.216.34"]  # the IP itself, so no second lookup can happen
    with pytest.raises(BlockedURL):
        await backend.connect_tcp("rebind.example", 80)
    assert inner.connected == ["93.184.216.34"]


async def test_dns_rebinding_blocked_through_the_real_client(monkeypatch):
    fake_dns(monkeypatch, ["192.168.0.10"])
    async with safe_client(5, "test") as client:
        result = await fetch(client, "http://innocent.example/", retries=0)
    assert result.error.startswith("Blocked")


async def test_redirect_to_metadata_address_is_blocked(site):
    async with safe_client(5, "test") as client:
        result = await fetch(client, f"{site}/to-private", retries=0)
    assert result.error.startswith("Blocked") and result.body == b""


async def test_unix_sockets_refused():
    with pytest.raises(BlockedURL):
        await netguard.GuardedBackend().connect_unix_socket("/var/run/docker.sock")


async def test_environment_proxy_is_ignored(site, monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:1")
    async with safe_client(5, "test") as client:
        assert (await fetch(client, f"{site}/about")).status == 200


async def test_response_size_is_capped_even_when_compressed():
    bomb = gzip.compress(b"a" * 5_000_000)

    def handler(_request):
        return httpx.Response(
            200, headers={"content-encoding": "gzip", "content-type": "text/html"}, stream=httpx.ByteStream(bomb)
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch(client, "http://example.com/", max_bytes=100_000)
    assert len(result.body) == 100_000 and result.truncated


async def test_transient_errors_are_retried(monkeypatch):
    statuses = [503, 503, 200]

    def handler(_request):
        return httpx.Response(statuses.pop(0), stream=httpx.ByteStream(b""))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch(client, "http://example.com/", retries=2)
    assert result.status == 200 and not statuses
