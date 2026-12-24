"""One safe HTTP fetch: validated redirects, size cap, total deadline and retries."""

import asyncio
import time
import zlib
from dataclasses import dataclass, field

import httpcore
import httpx

from app.config import get_settings
from app.crawler.urls import normalize
from app.security.netguard import BlockedURL, check_url

RETRY_STATUS = {429, 502, 503, 504}
MAX_REDIRECTS = 8


@dataclass
class FetchResult:
    url: str
    final_url: str
    status: int = 0
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""
    elapsed_ms: int = 0
    redirects: list[dict] = field(default_factory=list)
    error: str = ""
    loop: bool = False
    truncated: bool = False

    @property
    def content_type(self) -> str:
        return self.headers.get("content-type", "")


async def _read_capped(response: httpx.Response, limit: int) -> tuple[bytes, bool]:
    """Read and decompress at most `limit` bytes, so a compression bomb cannot exhaust memory."""
    encoding = response.headers.get("content-encoding", "").strip().lower()
    if encoding in ("", "identity"):
        inflater = None
    elif encoding in ("gzip", "x-gzip", "deflate"):
        inflater = zlib.decompressobj(zlib.MAX_WBITS | 32)
    else:
        raise ValueError(f"Unsupported content encoding: {encoding[:40]}")
    out = bytearray()
    async for chunk in response.aiter_raw():
        out += inflater.decompress(chunk, limit + 1 - len(out)) if inflater else chunk
        if len(out) > limit:
            return bytes(out[:limit]), True
    return bytes(out), False


async def _once(client: httpx.AsyncClient, url: str, method: str, max_bytes: int, deadline: float):
    async with asyncio.timeout(deadline):
        async with client.stream(method, url) as response:
            headers = {k.lower(): v[:1000] for k, v in response.headers.items()}
            body, truncated = b"", False
            if method == "GET" and response.status_code not in (301, 302, 303, 307, 308):
                body, truncated = await _read_capped(response, max_bytes)
            return response.status_code, headers, body, truncated


async def fetch(
    client: httpx.AsyncClient, url: str, *, method: str = "GET", retries: int = 2, timeout: float = 15, max_bytes: int = 0
) -> FetchResult:
    max_bytes = max_bytes or get_settings().max_response_bytes
    result = FetchResult(url=url, final_url=url)
    seen = {url}
    current = url
    started = time.perf_counter()
    for _hop in range(MAX_REDIRECTS + 1):
        attempt = 0
        while True:
            try:
                check_url(current)
                hop_started = time.perf_counter()
                status, headers, body, truncated = await _once(client, current, method, max_bytes, timeout * 2)
                if status in RETRY_STATUS and attempt < retries:
                    attempt += 1
                    await asyncio.sleep(min(float(2**attempt) / 2, 8))
                    continue
                break
            except BlockedURL as exc:
                result.error = f"Blocked: {exc}"
                result.final_url = current
                return result
            except (
                httpx.TimeoutException,
                httpx.TransportError,
                httpcore.ConnectError,
                httpcore.ConnectTimeout,
                TimeoutError,
            ) as exc:
                if attempt < retries:
                    attempt += 1
                    await asyncio.sleep(float(2**attempt) / 4)
                    continue
                timed_out = isinstance(exc, (TimeoutError, httpx.TimeoutException, httpcore.ConnectTimeout))
                result.error = "Timed out" if timed_out else f"Connection failed: {str(exc)[:200] or type(exc).__name__}"
                result.final_url = current
                return result
            except (ValueError, zlib.error, httpx.HTTPError) as exc:
                result.error = f"Invalid response: {str(exc)[:200]}"
                result.final_url = current
                return result
        result.status, result.headers, result.body, result.truncated = status, headers, body, truncated
        result.final_url = current
        result.elapsed_ms = int((time.perf_counter() - hop_started) * 1000)
        if status not in (301, 302, 303, 307, 308):
            return result
        target = normalize(headers.get("location", ""), current) if headers.get("location") else None
        if not target:
            result.error = "Redirect without a usable Location header"
            return result
        result.redirects.append({"from": current, "to": target, "status": status})
        if target in seen:
            result.error, result.loop, result.final_url = "Redirect loop", True, target
            return result
        seen.add(target)
        current = target
    result.error = "Too many redirects"
    result.elapsed_ms = int((time.perf_counter() - started) * 1000)
    return result
