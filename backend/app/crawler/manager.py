"""Runs crawl jobs as background tasks inside the API process (single worker)."""

import asyncio
import logging

from sqlalchemy import select

from app.config import get_settings
from app.crawler.engine import Crawler, CrawlError, finish
from app.models import CrawledPage, CrawlJob, DiscoveredLink, SitemapEntry, now

log = logging.getLogger("openseo.manager")


class TooManyJobs(Exception):
    pass


class JobManager:
    def __init__(self, session_factory) -> None:
        self.sessions = session_factory
        self.jobs: dict[int, tuple[asyncio.Task, asyncio.Event]] = {}

    def ensure_capacity(self) -> None:
        if len(self.jobs) >= get_settings().max_concurrent_jobs:
            raise TooManyJobs("Too many crawls are running. Wait for one to finish or cancel it.")

    def start(self, crawl_id: int) -> None:
        cancel = asyncio.Event()
        task = asyncio.create_task(self._run(crawl_id, cancel))
        self.jobs[crawl_id] = (task, cancel)
        task.add_done_callback(lambda _t: self.jobs.pop(crawl_id, None))

    async def _run(self, crawl_id: int, cancel: asyncio.Event) -> None:
        try:
            with self.sessions() as db, db.begin():
                job = db.get(CrawlJob, crawl_id)
                job.status, job.started_at = "running", now()
            await Crawler(self.sessions, crawl_id, cancel).run()
        except asyncio.CancelledError:
            self._mark(crawl_id, "interrupted", "The server stopped while this crawl was running.")
            raise
        except CrawlError as exc:
            self._mark(crawl_id, "failed", str(exc))
        except Exception as exc:
            log.exception("crawl %s failed", crawl_id)
            self._mark(crawl_id, "failed", f"{type(exc).__name__}: the crawl stopped unexpectedly. See the server log.")

    def _mark(self, crawl_id: int, status: str, error: str) -> None:
        with self.sessions() as db, db.begin():
            job = db.get(CrawlJob, crawl_id)
            if job:
                job.status, job.error, job.finished_at, job.current_url = status, error, now(), ""

    def cancel(self, crawl_id: int) -> bool:
        if crawl_id not in self.jobs:
            return False
        self.jobs[crawl_id][1].set()
        return True

    async def wait(self, crawl_id: int) -> None:
        if crawl_id in self.jobs:
            await asyncio.shield(self.jobs[crawl_id][0])

    async def shutdown(self) -> None:
        for _task, cancel in self.jobs.values():
            cancel.set()
        tasks = [t for t, _ in self.jobs.values()]
        if tasks:
            _done, pending = await asyncio.wait(tasks, timeout=20)
            for t in pending:
                t.cancel()
            await asyncio.gather(*pending, return_exceptions=True)

    def recover(self) -> int:
        """After a crash: audit whatever was saved and mark those jobs as interrupted."""
        with self.sessions() as db:
            stale = [
                (j.id, j.start_url, dict(j.site))
                for j in db.scalars(select(CrawlJob).where(CrawlJob.status.in_(["queued", "running"])))
            ]
        for crawl_id, start, site in stale:
            try:
                with self.sessions() as db:
                    pages = []
                    links: dict[str, list] = {}
                    for x in db.scalars(select(DiscoveredLink).where(DiscoveredLink.crawl_id == crawl_id)):
                        links.setdefault(x.source_url, []).append(
                            {"url": x.target_url, "anchor": x.anchor, "internal": x.internal, "nofollow": x.nofollow}
                        )
                    for r in db.scalars(select(CrawledPage).where(CrawledPage.crawl_id == crawl_id)):
                        data = {**r.meta.data, "links": links.get(r.url, [])} if r.is_html else {}
                        pages.append(
                            {
                                "url": r.url,
                                "final_url": r.final_url,
                                "status": r.status,
                                "error": r.error,
                                "content_type": r.content_type,
                                "size": r.size,
                                "response_ms": r.response_ms,
                                "depth": r.depth,
                                "source": r.source,
                                "is_html": r.is_html,
                                "redirects": r.redirects,
                                "headers": r.headers,
                                "data": data,
                            }
                        )
                    maps = set(db.scalars(select(SitemapEntry.url).where(SitemapEntry.crawl_id == crawl_id)))
                finish(self.sessions, crawl_id, pages, {**site, "start_url": start}, maps, {}, "interrupted")
            except Exception:
                log.exception("could not recover crawl %s", crawl_id)
                self._mark(crawl_id, "failed", "Could not recover after a restart.")
        return len(stale)
