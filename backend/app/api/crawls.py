import asyncio
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app import schemas
from app.api.common import ACTIVE, crawl_out, get_db, issue_rows, need, utc
from app.models import (
    AuditReport,
    CrawledPage,
    CrawlJob,
    DiscoveredLink,
    PageMetadata,
    Project,
    ProjectSetting,
    SeoIssue,
    SitemapEntry,
)
from app.reports.export import ISSUE_FIELDS, to_csv, to_json
from app.reports.pdf import build_pdf

router = APIRouter(prefix="/api/crawls", tags=["crawls"])


def _out(db: Session, job: CrawlJob):
    return crawl_out(job, need(db, Project, job.project_id).name)


def _like(text: str) -> str:
    return "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def page_row(r: CrawledPage) -> dict:
    m = r.meta
    return {
        "id": r.id,
        "url": r.url,
        "final_url": r.final_url,
        "status": r.status,
        "error": r.error,
        "depth": r.depth,
        "source": r.source,
        "is_html": r.is_html,
        "indexable": r.indexable,
        "score": r.score,
        "content_type": r.content_type,
        "size": r.size,
        "response_ms": r.response_ms,
        "title": m.title,
        "description": m.description,
        "h1": m.h1,
        "canonical": m.canonical,
        "word_count": m.word_count,
        "internal_links": m.internal_links,
        "external_links": m.external_links,
        "image_count": m.image_count,
    }


def summary_of(db: Session, job: CrawlJob) -> dict:
    severity = dict(
        db.execute(select(SeoIssue.severity, func.count()).where(SeoIssue.crawl_id == job.id).group_by(SeoIssue.severity)).all()
    )
    category = dict(
        db.execute(select(SeoIssue.category, func.count()).where(SeoIssue.crawl_id == job.id).group_by(SeoIssue.category)).all()
    )
    codes = dict(
        db.execute(
            select(CrawledPage.status, func.count()).where(CrawledPage.crawl_id == job.id).group_by(CrawledPage.status)
        ).all()
    )
    pages = select(func.count()).select_from(CrawledPage).where(CrawledPage.crawl_id == job.id)
    crit = set(db.scalars(select(SeoIssue.url).where(SeoIssue.crawl_id == job.id, SeoIssue.severity == "critical")))
    warn = set(db.scalars(select(SeoIssue.url).where(SeoIssue.crawl_id == job.id, SeoIssue.severity == "warning")))
    urls = set(db.scalars(select(CrawledPage.url).where(CrawledPage.crawl_id == job.id)))
    return {
        "urls": len(urls),
        "html_pages": db.scalar(pages.where(CrawledPage.is_html)),
        "indexable": db.scalar(pages.where(CrawledPage.indexable)),
        "healthy_urls": len(urls - crit - warn),
        "warning_urls": len(urls & warn - crit),
        "critical_urls": len(urls & crit),
        "issues_by_severity": {k: severity.get(k, 0) for k in ("critical", "warning", "recommendation", "info")},
        "issues_by_category": category,
        "status_codes": {str(k): v for k, v in sorted(codes.items())},
        "sitemap_urls": db.scalar(select(func.count()).select_from(SitemapEntry).where(SitemapEntry.crawl_id == job.id)),
    }


@router.get("", response_model=list[schemas.CrawlOut])
def list_crawls(project_id: int | None = None, limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    query = select(CrawlJob, Project.name).join(Project).order_by(CrawlJob.id.desc()).limit(limit)
    if project_id:
        query = query.where(CrawlJob.project_id == project_id)
    return [crawl_out(job, name) for job, name in db.execute(query)]


@router.get("/{crawl_id}", response_model=schemas.CrawlOut)
def get_crawl(crawl_id: int, db: Session = Depends(get_db)):
    return _out(db, need(db, CrawlJob, crawl_id))


@router.delete("/{crawl_id}", status_code=204)
def delete_crawl(crawl_id: int, db: Session = Depends(get_db)):
    job = need(db, CrawlJob, crawl_id)
    if job.status in ACTIVE:
        raise HTTPException(409, "Cancel the crawl before deleting it")
    db.delete(job)
    db.commit()


@router.post("/{crawl_id}/cancel", response_model=schemas.CrawlOut)
async def cancel_crawl(crawl_id: int, request: Request, db: Session = Depends(get_db)):
    job = need(db, CrawlJob, crawl_id)
    if job.status not in ACTIVE or not request.app.state.manager.cancel(crawl_id):
        raise HTTPException(409, "This crawl is not running")
    return _out(db, job)


@router.get("/{crawl_id}/events")
async def events(crawl_id: int, request: Request):
    """Server-Sent Events with live progress; the stream ends when the crawl does."""
    sessions = request.app.state.sessions
    with sessions() as db:
        need(db, CrawlJob, crawl_id)

    async def stream():
        while not await request.is_disconnected():
            with sessions() as db:
                job = db.get(CrawlJob, crawl_id)
                if job is None:
                    return
                payload = _out(db, job).model_dump(mode="json")
            yield f"data: {json.dumps(payload)}\n\n"
            if payload["status"] not in ACTIVE:
                return
            await asyncio.sleep(1)

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"}
    )


@router.get("/{crawl_id}/summary")
def summary(crawl_id: int, db: Session = Depends(get_db)):
    job = need(db, CrawlJob, crawl_id)
    site = {k: v for k, v in (job.site or {}).items() if k != "robots_blocked"}
    return {
        "crawl": _out(db, job),
        "summary": summary_of(db, job),
        "scores": job.scores,
        "site": site,
        "robots_blocked": (job.site or {}).get("robots_blocked", []),
    }


SORTABLE = {
    "url": CrawledPage.url,
    "status": CrawledPage.status,
    "score": CrawledPage.score,
    "depth": CrawledPage.depth,
    "response_ms": CrawledPage.response_ms,
    "size": CrawledPage.size,
    "title": PageMetadata.title,
    "word_count": PageMetadata.word_count,
}


@router.get("/{crawl_id}/pages", response_model=schemas.Page)
def pages(
    crawl_id: int,
    q: str = Query("", max_length=200),
    status: Literal["", "2xx", "3xx", "4xx", "5xx", "failed"] = "",
    indexable: bool | None = None,
    sort: str = "url",
    order: Literal["asc", "desc"] = "asc",
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
):
    need(db, CrawlJob, crawl_id)
    where = [CrawledPage.crawl_id == crawl_id]
    if q:
        like = _like(q)
        where.append(or_(CrawledPage.url.ilike(like, escape="\\"), PageMetadata.title.ilike(like, escape="\\")))
    if status == "failed":
        where.append(CrawledPage.status == 0)
    elif status:
        base = int(status[0]) * 100
        where.append(CrawledPage.status.between(base, base + 99))
    if indexable is not None:
        where.append(CrawledPage.indexable == indexable)
    if sort not in SORTABLE:
        raise HTTPException(422, f"sort must be one of {', '.join(SORTABLE)}")
    column = SORTABLE[sort]
    base_query = select(CrawledPage).join(PageMetadata).where(*where)
    total = db.scalar(select(func.count()).select_from(base_query.subquery()))
    rows = db.scalars(
        base_query.order_by(column.desc() if order == "desc" else column.asc(), CrawledPage.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique()
    return {"items": [page_row(r) for r in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/{crawl_id}/pages/{page_id}")
def page_detail(crawl_id: int, page_id: int, db: Session = Depends(get_db)):
    row = need(db, CrawledPage, page_id)
    if row.crawl_id != crawl_id:
        raise HTTPException(404, "Not found")
    out_links = db.scalars(
        select(DiscoveredLink).where(DiscoveredLink.crawl_id == crawl_id, DiscoveredLink.source_url == row.url).limit(500)
    )
    in_links = db.scalars(
        select(DiscoveredLink.source_url)
        .where(DiscoveredLink.crawl_id == crawl_id, DiscoveredLink.target_url == row.url)
        .distinct()
        .limit(500)
    )
    return {
        **page_row(row),
        "redirects": row.redirects,
        "headers": row.headers,
        "data": row.meta.data,
        "fetched_at": utc(row.fetched_at).isoformat(),
        "links": [{"url": x.target_url, "anchor": x.anchor, "internal": x.internal, "nofollow": x.nofollow} for x in out_links],
        "linked_from": list(in_links),
        "issues": issue_rows(db, SeoIssue.crawl_id == crawl_id, SeoIssue.url == row.url),
    }


@router.get("/{crawl_id}/structured")
def structured(crawl_id: int, db: Session = Depends(get_db)):
    need(db, CrawlJob, crawl_id)
    rows = db.scalars(select(CrawledPage).where(CrawledPage.crawl_id == crawl_id, CrawledPage.is_html).order_by(CrawledPage.url))
    return [{"page_id": r.id, "url": r.url, **r.meta.data.get("structured", {"items": [], "errors": []})} for r in rows]


@router.get("/{crawl_id}/issues")
def crawl_issues(crawl_id: int, db: Session = Depends(get_db)):
    need(db, CrawlJob, crawl_id)
    return issue_rows(db, SeoIssue.crawl_id == crawl_id)


def report_data(db: Session, job: CrawlJob) -> dict:
    project = need(db, Project, job.project_id)
    setting = db.scalar(
        select(ProjectSetting).where(ProjectSetting.project_id == project.id, ProjectSetting.key == "prepared_for")
    )
    s = summary_of(db, job)
    return {
        "project": {"id": project.id, "name": project.name, "description": project.description},
        "prepared_for": setting.value if setting else "",
        "start_url": job.start_url,
        "audit_date": utc(job.finished_at or job.created_at).strftime("%d %B %Y, %H:%M UTC"),
        "status": job.status,
        "summary": {
            "URLs checked": s["urls"],
            "HTML pages": s["html_pages"],
            "Indexable pages": s["indexable"],
            "Healthy URLs": s["healthy_urls"],
            "URLs with warnings": s["warning_urls"],
            "URLs with critical issues": s["critical_urls"],
            "URLs in sitemap": s["sitemap_urls"],
        },
        "scores": job.scores,
        "issues": issue_rows(db, SeoIssue.crawl_id == job.id),
    }


@router.get("/{crawl_id}/report")
def report(crawl_id: int, format: Literal["pdf", "csv", "json"] = "pdf", db: Session = Depends(get_db)):
    job = need(db, CrawlJob, crawl_id)
    if job.status in ACTIVE:
        raise HTTPException(409, "Wait for the crawl to finish before creating a report")
    if job.status == "failed":
        raise HTTPException(409, "This crawl failed, so there is nothing reliable to report")
    data = report_data(db, job)
    if format == "pdf":
        content, mime = build_pdf(data), "application/pdf"
    elif format == "csv":
        content, mime = to_csv(data["issues"], ISSUE_FIELDS), "text/csv; charset=utf-8"
    else:
        data["pages"] = [page_row(r) for r in db.scalars(select(CrawledPage).where(CrawledPage.crawl_id == crawl_id))]
        content, mime = to_json(data), "application/json"
    db.add(AuditReport(crawl_id=crawl_id, format=format, size=len(content)))
    db.commit()
    return Response(
        content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="openseo-audit-{crawl_id}.{format}"'}
    )
