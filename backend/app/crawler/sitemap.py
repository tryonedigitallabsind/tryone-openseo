"""robots.txt and XML sitemap handling."""

import zlib
from dataclasses import dataclass, field

import httpx
from lxml import etree
from protego import Protego

from app.config import get_settings
from app.crawler.fetcher import fetch
from app.crawler.urls import normalize, origin

MAX_SITEMAPS = 30
MAX_ENTRIES = 20_000


@dataclass
class Robots:
    url: str
    status: int = 0
    text: str = ""
    error: str = ""
    parser: Protego | None = None

    def allowed(self, url: str, agent: str) -> bool:
        # RFC 9309: a server error means "assume disallowed"; 4xx means no restrictions.
        if self.status >= 500 or (self.status == 0 and self.error):
            return False
        return self.parser.can_fetch(url, agent) if self.parser else True

    def delay(self, agent: str) -> float:
        value = self.parser.crawl_delay(agent) if self.parser else None
        return min(float(value), 30.0) if value else 0.0

    @property
    def sitemaps(self) -> list[str]:
        return list(self.parser.sitemaps) if self.parser else []


def parse_robots(url: str, text: str, status: int = 200) -> Robots:
    return Robots(url=url, status=status, text=text[:100_000], parser=Protego.parse(text))


async def load_robots(client: httpx.AsyncClient, site_url: str, timeout: float = 15) -> Robots:
    url = origin(site_url) + "/robots.txt"
    res = await fetch(client, url, timeout=timeout, max_bytes=512_000)
    if res.status == 200 and not res.error:
        return parse_robots(url, res.body.decode("utf-8", "replace"))
    return Robots(url=url, status=res.status, error=res.error)


def parse_sitemap(data: bytes, base: str) -> tuple[str, list[tuple[str, str]]]:
    """Returns ("urlset" | "index", [(url, lastmod)]). Raises ValueError for invalid XML."""
    if data[:2] == b"\x1f\x8b":
        inflater = zlib.decompressobj(zlib.MAX_WBITS | 32)
        try:
            data = inflater.decompress(data, 10 * 1024 * 1024)
        except zlib.error as exc:
            raise ValueError("Invalid gzip data") from exc
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    try:
        root = etree.fromstring(data, parser)  # noqa: S320 - entity resolution and network are disabled
    except (etree.XMLSyntaxError, ValueError) as exc:
        raise ValueError(f"Invalid XML: {str(exc)[:150]}") from exc
    if root is None or not isinstance(root.tag, str):
        raise ValueError("Empty XML document")
    kind = etree.QName(root).localname
    if kind not in ("urlset", "sitemapindex"):
        raise ValueError(f"Root element is <{kind[:40]}>, expected <urlset> or <sitemapindex>")
    entries = []
    for node in root:
        if not isinstance(node.tag, str):
            continue
        values = {etree.QName(c).localname: (c.text or "").strip() for c in node if isinstance(c.tag, str)}
        url = normalize(values.get("loc", ""), base) if values.get("loc") else None
        if url:
            entries.append((url, values.get("lastmod", "")[:64]))
    return ("index" if kind == "sitemapindex" else "urlset"), entries


@dataclass
class SitemapResult:
    entries: dict[str, tuple[str, str]] = field(default_factory=dict)  # url -> (sitemap, lastmod)
    files: list[dict] = field(default_factory=list)


async def load_sitemaps(client: httpx.AsyncClient, site_url: str, robots: Robots | None, timeout: float = 15) -> SitemapResult:
    result = SitemapResult()
    queue = list(robots.sitemaps if robots else []) or [origin(site_url) + "/sitemap.xml"]
    seen: set[str] = set()
    while queue and len(seen) < MAX_SITEMAPS and len(result.entries) < MAX_ENTRIES:
        url = normalize(queue.pop(0))
        if not url or url in seen:
            continue
        seen.add(url)
        res = await fetch(client, url, timeout=timeout, max_bytes=max(get_settings().max_response_bytes, 5 * 1024 * 1024))
        info = {"url": url, "status": res.status, "error": res.error, "type": "", "count": 0}
        result.files.append(info)
        if res.status != 200 or res.error:
            continue
        try:
            kind, entries = parse_sitemap(res.body, url)
        except ValueError as exc:
            info["error"] = str(exc)
            continue
        info["type"], info["count"] = kind, len(entries)
        if kind == "index":
            queue += [u for u, _ in entries]
        else:
            for u, lastmod in entries[: MAX_ENTRIES - len(result.entries)]:
                result.entries.setdefault(u, (url, lastmod))
    return result
