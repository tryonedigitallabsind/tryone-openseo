"""The crawl itself: breadth-first, polite, cancellable, saved page by page."""

import asyncio
import fnmatch
import logging
import re
from collections import deque
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select

from app.audit.analyze import is_indexable, page_findings, site_findings
from app.audit.checks import CHECKS, Finding
from app.audit.extract import extract
from app.audit.scoring import page_score, score
from app.config import get_settings
from app.crawler.fetcher import FetchResult, fetch
from app.crawler.sitemap import Robots, load_robots, load_sitemaps
from app.crawler.urls import normalize, same_site
from app.models import CrawledPage, CrawlJob, DiscoveredLink, PageMetadata, SeoIssue, SitemapEntry, now
from app.security.netguard import safe_client

log = logging.getLogger("openseo.crawler")


class CrawlError(Exception):
    """A crawl that cannot proceed; the message is safe to show to the user."""


AGENTS = {
    "openseo": "TryoneOpenSEO/1.0 (+https://www.tryonedigitallabsind.com/)",
    "openseo-mobile": "Mozilla/5.0 (Linux; Android 14; Mobile) TryoneOpenSEO/1.0 (+https://www.tryonedigitallabsind.com/)",
}
ROBOTS_TOKEN = "TryoneOpenSEO"  # noqa: S105 - a robots.txt user-agent name
MAX_EXTERNAL_CHECKS = 200
SKIP_EXTENSIONS = re.compile(
    r"\.(jpe?g|png|gif|webp|avif|svg|ico|css|js|mjs|woff2?|ttf|eot|mp4|webm|mp3|zip|gz|rar|7z|exe|dmg|apk|iso)$", re.I
)


def matches(url: str, patterns: list[str]) -> bool:
    """Patterns are shell-style wildcards, or plain substrings. No regular expressions, so no runaway matching."""
    return any(fnmatch.fnmatchcase(url, p) if "*" in p or "?" in p else p in url for p in patterns)


class Crawler:
    def __init__(self, session_factory, crawl_id: int, cancel: asyncio.Event) -> None:
        self.sessions, self.crawl_id, self.cancel = session_factory, crawl_id, cancel
        with session_factory() as db:
            job = db.get(CrawlJob, crawl_id)
            self.project_id, self.cfg, self.start = job.project_id, dict(job.config), job.start_url
        self.agent = AGENTS.get(self.cfg.get("user_agent", ""), AGENTS["openseo"])
        self.pages: list[dict] = []
        self.queue: deque[tuple[str, int | None, str]] = deque()
        self.seen: set[str] = set()
        self.site: dict = {"start_url": self.start, "robots_blocked": []}
        self.robots = Robots(url="")
        self.depth_limited = False
        self.delay = self.cfg["delay_ms"] / 1000
        self._pace = asyncio.Lock()
        self._next_slot = 0.0

    # ---- queueing ----
    def allowed_by_filters(self, url: str) -> bool:
        if url == self.start:
            return True
        include, exclude = self.cfg.get("include") or [], self.cfg.get("exclude") or []
        return (not include or matches(url, include)) and not matches(url, exclude)

    def enqueue(self, url: str, depth: int | None, source: str) -> None:
        if url in self.seen or not same_site(url, self.start) or SKIP_EXTENSIONS.search(urlsplit(url).path):
            return
        if depth is not None and depth > self.cfg["max_depth"]:
            self.depth_limited = True
            return
        if not self.allowed_by_filters(url):
            return
        self.seen.add(url)
        if self.cfg["respect_robots"] and not self.robots.allowed(url, ROBOTS_TOKEN):
            if len(self.site["robots_blocked"]) < 500:
                self.site["robots_blocked"].append(url)
            return
        self.queue.append((url, depth, source))

    async def pace(self) -> None:
        """One shared clock, so the delay applies across all concurrent workers."""
        async with self._pace:
            loop = asyncio.get_running_loop()
            wait = self._next_slot - loop.time()
            if wait > 0:
                await asyncio.sleep(wait)
            self._next_slot = loop.time() + self.delay

    async def get(self, client, url: str, method: str = "GET", retries: int = 2) -> FetchResult:
        await self.pace()
        return await fetch(client, url, method=method, retries=retries, timeout=self.cfg["timeout"])

    # ---- one page ----
    def to_page(self, res: FetchResult, depth, source) -> dict:
        ctype = res.content_type.lower()
        is_html = res.status == 200 and not res.error and ("text/html" in ctype or "application/xhtml" in ctype)
        data: dict = {}
        if is_html:
            charset = ctype.split("charset=")[-1].split(";")[0].strip('" ') if "charset=" in ctype else None
            data = extract(res.body, res.final_url, charset)
            data["truncated"] = res.truncated
        keep = (
            "strict-transport-security",
            "content-security-policy",
            "x-content-type-options",
            "referrer-policy",
            "x-frame-options",
            "x-robots-tag",
            "content-type",
            "cache-control",
            "content-encoding",
            "last-modified",
        )
        status, redirects = res.status, res.redirects
        if redirects and not res.error:
            # The requested URL answered with a redirect; keep where it ended up separately.
            redirects = [*redirects[:-1], {**redirects[-1], "final_status": res.status}]
            status = redirects[0]["status"]
        return {
            "url": res.url,
            "final_url": res.final_url,
            "status": status,
            "error": res.error,
            "loop": res.loop,
            "content_type": res.content_type[:200],
            "size": len(res.body),
            "response_ms": res.elapsed_ms,
            "depth": depth,
            "source": source,
            "is_html": is_html,
            "redirects": redirects,
            "headers": {k: v for k, v in res.headers.items() if k in keep},
            "data": data,
        }

    def save(self, page: dict, current: str) -> None:
        d = page["data"]
        with self.sessions() as db, db.begin():
            row = CrawledPage(
                crawl_id=self.crawl_id,
                url=page["url"],
                final_url=page["final_url"],
                status=page["status"],
                error=page["error"][:300],
                content_type=page["content_type"],
                size=page["size"],
                response_ms=page["response_ms"],
                depth=page["depth"],
                source=page["source"],
                is_html=page["is_html"],
                indexable=is_indexable(page),
                redirects=page["redirects"],
                headers=page["headers"],
            )
            links = d.get("links", [])
            row.meta = PageMetadata(
                title=d.get("title", "")[:1000],
                description=d.get("description", "")[:2000],
                h1=(d.get("h1") or [""])[0],
                canonical=d.get("canonical", "")[:2048],
                word_count=d.get("word_count", 0),
                internal_links=sum(x["internal"] for x in links),
                external_links=sum(not x["internal"] for x in links),
                image_count=d.get("image_count", 0),
                data={k: v for k, v in d.items() if k != "links"},
            )
            db.add(row)
            db.add_all(
                DiscoveredLink(
                    crawl_id=self.crawl_id,
                    source_url=page["url"],
                    target_url=x["url"],
                    anchor=x["anchor"],
                    internal=x["internal"],
                    nofollow=x["nofollow"],
                )
                for x in links
            )
            job = db.get(CrawlJob, self.crawl_id)
            job.pages_crawled, job.pages_queued, job.current_url = len(self.pages), len(self.queue), current

    async def visit(self, client, url: str, depth, source) -> None:
        try:
            res = await self.get(client, url)
            page = self.to_page(res, depth, source)
            target = res.final_url if res.redirects and not res.error else None
            if target:
                # The redirecting URL is recorded as such; the destination is crawled as its own page.
                page["is_html"], page["data"] = False, {}
            if len(self.pages) >= self.cfg["max_pages"]:
                return
            self.pages.append(page)
            if target:
                self.enqueue(target, depth, source)
            elif page["is_html"]:
                next_depth = None if depth is None else depth + 1
                for link in page["data"]["links"]:
                    if link["internal"] and not link["nofollow"]:
                        self.enqueue(link["url"], next_depth, "link" if source != "sitemap" else "sitemap")
                for extra in page["data"]["pagination"].values():
                    if extra:
                        self.enqueue(extra, next_depth, source)
            self.save(page, url)
        except asyncio.CancelledError:
            raise
        except Exception:  # one bad URL must never end the crawl
            log.exception("crawl %s: failed on %s", self.crawl_id, url)
            failed = self.to_page(
                FetchResult(url=url, final_url=url, error="Internal error while processing this page"), depth, source
            )
            self.pages.append(failed)
            self.save(failed, url)

    async def drain(self, client) -> None:
        running: set[asyncio.Task] = set()
        try:
            while (self.queue or running) and not self.cancel.is_set():
                while (
                    self.queue
                    and len(running) < self.cfg["concurrency"]
                    and len(self.pages) + len(running) < self.cfg["max_pages"]
                ):
                    running.add(asyncio.create_task(self.visit(client, *self.queue.popleft())))
                if not running:
                    break
                stop = asyncio.create_task(self.cancel.wait())
                done, _ = await asyncio.wait(running | {stop}, return_when=asyncio.FIRST_COMPLETED)
                stop.cancel()
                running -= done
        finally:
            for task in running:
                task.cancel()
            await asyncio.gather(*running, return_exceptions=True)

    async def check_variants(self, client) -> None:
        parts = urlsplit(self.start)
        if parts.port:
            return
        host = parts.hostname or ""
        other = host[4:] if host.startswith("www.") else f"www.{host}"
        variants = {"www_variant": urlunsplit((parts.scheme, other, "/", "", ""))}
        if parts.scheme == "https":
            variants["http_variant"] = urlunsplit(("http", host, "/", "", ""))
        for key, url in variants.items():
            res = await self.get(client, url, retries=0)
            self.site[key] = {"url": url, "status": res.status if not res.error else 0, "redirected": bool(res.redirects)}

    async def check_external(self, client) -> dict[str, int]:
        targets = list(dict.fromkeys(x["url"] for p in self.pages for x in p["data"].get("links", []) if not x["internal"]))[
            :MAX_EXTERNAL_CHECKS
        ]
        results: dict[str, int] = {}
        limit = asyncio.Semaphore(self.cfg["concurrency"])

        async def one(url: str) -> None:
            async with limit:
                if self.cancel.is_set():
                    return
                res = await self.get(client, url, method="HEAD", retries=1)
                if res.status in (400, 404, 405, 501):  # some servers mishandle HEAD
                    res = await self.get(client, url, retries=0)
                if res.error.startswith(("Blocked", "Invalid response")):
                    return  # not safely testable: say nothing rather than call it broken
                results[url] = 0 if res.error else res.status

        await asyncio.gather(*(one(u) for u in targets), return_exceptions=True)
        self.site["external_checked"] = len(results)
        return results

    # ---- run ----
    async def run(self) -> None:
        async with safe_client(self.cfg["timeout"], self.agent) as client:
            self.robots = await load_robots(client, self.start, self.cfg["timeout"])
            self.site["robots"] = {
                "url": self.robots.url,
                "status": self.robots.status,
                "error": self.robots.error,
                "text": self.robots.text[:20_000],
            }
            if self.robots.status == 0 and self.robots.error:
                raise CrawlError(f"Could not reach the website. {self.robots.error}")
            if self.cfg["respect_robots"]:
                self.delay = max(self.delay, self.robots.delay(ROBOTS_TOKEN))
            sitemaps = await load_sitemaps(client, self.start, self.robots, self.cfg["timeout"])
            self.site["sitemaps"] = sitemaps.files
            with self.sessions() as db, db.begin():
                db.add_all(
                    SitemapEntry(crawl_id=self.crawl_id, url=u, sitemap=s, lastmod=m) for u, (s, m) in sitemaps.entries.items()
                )
            self.enqueue(self.start, 0, "start")
            await self.drain(client)
            # Then pages that only the sitemap knows about.
            for url in sitemaps.entries:
                self.enqueue(url, None, "sitemap")
            await self.drain(client)
            link_status: dict[str, int] = {}
            if not self.cancel.is_set():
                await self.check_variants(client)
                if self.cfg["check_external"]:
                    link_status = await self.check_external(client)
        self.site["incomplete_links"] = self.depth_limited or len(self.pages) >= self.cfg["max_pages"]
        finish(
            self.sessions,
            self.crawl_id,
            self.pages,
            self.site,
            set(sitemaps.entries),
            link_status,
            "cancelled" if self.cancel.is_set() else "completed",
        )


def finish(
    sessions, crawl_id: int, pages: list[dict], site: dict, sitemap_urls: set[str], link_status: dict, status: str
) -> None:
    """Audit what was collected, store issues and scores, and close the job."""
    findings: list[Finding] = []
    for page in pages:
        findings += page_findings(page)
    site_level = site_findings(pages, site, sitemap_urls, link_status)
    # If not every page was read, "nothing links here" cannot be concluded.
    if status != "completed" or site.get("incomplete_links"):
        site_level = [f for f in site_level if f.code not in ("orphan",)]
    findings = list({f.fingerprint: f for f in findings + site_level}.values())

    codes: dict[str, list[str]] = {}
    for f in findings:
        codes.setdefault(f.url, []).append(f.code)
    html_pages = sum(p["is_html"] for p in pages)
    with sessions() as db, db.begin():
        job = db.get(CrawlJob, crawl_id)
        if job is None:
            return  # project deleted while crawling
        for f in findings:
            c = CHECKS[f.code]
            db.add(
                SeoIssue(
                    crawl_id=crawl_id,
                    project_id=job.project_id,
                    fingerprint=f.fingerprint,
                    code=f.code,
                    title=c.title,
                    severity=c.severity,
                    category=c.category,
                    kind=c.kind,
                    url=f.url,
                    explanation=f.explanation[:2000],
                    why=c.why,
                    fix=c.fix,
                )
            )
        for row in db.scalars(select(CrawledPage).where(CrawledPage.crawl_id == crawl_id)):
            row.score = page_score(codes.get(row.url, []))
        job.scores = score(findings, len(pages), html_pages)
        site = {
            **site,
            "html_pages": html_pages,
            "limit_reached": len(pages) >= job.config.get("max_pages", 0),
            "max_pages_limit": get_settings().max_pages_limit,
        }
        job.site = site
        job.status, job.finished_at, job.pages_crawled, job.pages_queued, job.current_url = status, now(), len(pages), 0, ""


def start_url_of(url: str) -> str:
    result = normalize(url if "://" in url else f"https://{url}")
    if not result:
        raise ValueError("Enter a valid http or https website address")
    return result
