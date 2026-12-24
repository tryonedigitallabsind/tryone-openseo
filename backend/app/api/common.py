import time
from collections import defaultdict, deque
from datetime import UTC

from fastapi import HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import CrawlJob, IssueStatus, ProjectSetting, SeoIssue
from app.schemas import CrawlConfig, CrawlOut, ProjectOut

ACTIVE = ("queued", "running")
FINISHED = ("completed", "cancelled", "interrupted")


def get_db(request: Request):
    with request.app.state.sessions() as session:
        yield session


def need(db: Session, model, ident: int):
    row = db.get(model, ident)
    if row is None:
        raise HTTPException(404, "Not found")
    return row


def utc(value):
    return value.replace(tzinfo=UTC) if value and value.tzinfo is None else value


def crawl_out(job: CrawlJob, name: str) -> CrawlOut:
    return CrawlOut(
        id=job.id,
        project_id=job.project_id,
        project_name=name,
        status=job.status,
        start_url=job.start_url,
        config=job.config,
        created_at=utc(job.created_at),
        started_at=utc(job.started_at),
        finished_at=utc(job.finished_at),
        pages_crawled=job.pages_crawled,
        pages_queued=job.pages_queued,
        current_url=job.current_url,
        error=job.error,
        score=(job.scores or {}).get("overall"),
    )


def project_out(db: Session, project) -> ProjectOut:
    last = db.scalar(select(CrawlJob).where(CrawlJob.project_id == project.id).order_by(CrawlJob.id.desc()).limit(1))
    setting = db.scalar(
        select(ProjectSetting).where(ProjectSetting.project_id == project.id, ProjectSetting.key == "prepared_for")
    )
    return ProjectOut(
        id=project.id,
        name=project.name,
        url=project.url,
        description=project.description,
        prepared_for=setting.value if setting else "",
        config=CrawlConfig.model_validate(project.config.data if project.config else {}),
        created_at=utc(project.created_at),
        updated_at=utc(project.updated_at),
        crawl_count=db.scalar(select(func.count()).select_from(CrawlJob).where(CrawlJob.project_id == project.id)) or 0,
        last_crawl=crawl_out(last, project.name) if last else None,
    )


def issue_rows(db: Session, *where) -> list[dict]:
    """Issues joined with their saved resolved state and notes."""
    query = (
        select(SeoIssue, IssueStatus)
        .outerjoin(
            IssueStatus, (IssueStatus.project_id == SeoIssue.project_id) & (IssueStatus.fingerprint == SeoIssue.fingerprint)
        )
        .where(*where)
        .order_by(SeoIssue.id)
    )
    return [
        {
            "id": i.id,
            "crawl_id": i.crawl_id,
            "project_id": i.project_id,
            "fingerprint": i.fingerprint,
            "code": i.code,
            "title": i.title,
            "severity": i.severity,
            "category": i.category,
            "kind": i.kind,
            "url": i.url,
            "explanation": i.explanation,
            "why": i.why,
            "fix": i.fix,
            "detected_at": utc(i.detected_at).isoformat(),
            "resolved": bool(s and s.resolved),
            "note": s.note if s else "",
        }
        for i, s in db.execute(query)
    ]


class RateLimiter:
    """Small in-memory limiter for endpoints that make outgoing requests."""

    def __init__(self) -> None:
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, request: Request) -> None:
        key = request.client.host if request.client else "?"
        window, stamp = self.hits[key], time.monotonic()
        while window and stamp - window[0] > 60:
            window.popleft()
        if len(window) >= get_settings().rate_limit_per_minute:
            raise HTTPException(429, "Too many requests. Try again in a minute.")
        window.append(stamp)
