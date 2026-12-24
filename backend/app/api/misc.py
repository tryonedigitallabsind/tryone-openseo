"""Dashboard, issues, sitemaps, structured data, reports, comparisons and settings."""

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import schemas
from app.api.common import FINISHED, crawl_out, get_db, issue_rows, need, utc
from app.api.crawls import summary_of
from app.api.projects import clean_url
from app.audit.compare import compare
from app.audit.extract import extract
from app.config import get_settings
from app.crawler.engine import AGENTS
from app.crawler.fetcher import fetch
from app.crawler.sitemap import load_robots, load_sitemaps, parse_robots
from app.models import (
    AuditComparison,
    AuditReport,
    CrawledPage,
    CrawlJob,
    IssueStatus,
    Project,
    SeoIssue,
    SitemapEntry,
)
from app.reports.export import ISSUE_FIELDS, to_csv, to_json
from app.security.netguard import safe_client

router = APIRouter(prefix="/api")


def latest_per_project(db: Session) -> list[tuple[CrawlJob, str]]:
    ids = select(func.max(CrawlJob.id)).where(CrawlJob.status == "completed").group_by(CrawlJob.project_id)
    return [(j, n) for j, n in db.execute(select(CrawlJob, Project.name).join(Project).where(CrawlJob.id.in_(ids)))]


@router.get("/dashboard", tags=["dashboard"])
def dashboard(db: Session = Depends(get_db)):
    """Current figures come from the latest completed crawl of each project; partial crawls would understate them."""
    totals = {"urls": 0, "healthy_urls": 0, "warning_urls": 0, "critical_urls": 0}
    severity = {"critical": 0, "warning": 0, "recommendation": 0, "info": 0}
    category: dict[str, int] = {}
    projects, scores = [], []
    for job, name in latest_per_project(db):
        s = summary_of(db, job)
        for key in totals:
            totals[key] += s[key]
        for key, value in s["issues_by_severity"].items():
            severity[key] += value
        for key, value in s["issues_by_category"].items():
            category[key] = category.get(key, 0) + value
        score = (job.scores or {}).get("overall")
        if score is not None:
            scores.append(score)
        projects.append({"id": job.project_id, "name": name, "crawl_id": job.id, "score": score, **{k: s[k] for k in totals}})
    recent = db.execute(select(CrawlJob, Project.name).join(Project).order_by(CrawlJob.id.desc()).limit(20))
    return {
        "total_projects": db.scalar(select(func.count()).select_from(Project)),
        "total_crawls": db.scalar(select(func.count()).select_from(CrawlJob)),
        "total_urls_all_crawls": db.scalar(select(func.count()).select_from(CrawledPage)),
        **totals,
        "average_score": round(sum(scores) / len(scores), 1) if scores else None,
        "issues_by_severity": severity,
        "issues_by_category": category,
        "projects": projects,
        "history": [crawl_out(j, n) for j, n in recent],
    }


@router.get("/issues", response_model=schemas.Page, tags=["issues"])
def list_issues(
    crawl_id: int,
    severity: Literal["", "critical", "warning", "recommendation", "info"] = "",
    category: str = Query("", max_length=32),
    code: str = Query("", max_length=64),
    q: str = Query("", max_length=200),
    resolved: bool | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    db: Session = Depends(get_db),
):
    need(db, CrawlJob, crawl_id)
    where = [SeoIssue.crawl_id == crawl_id]
    for column, value in ((SeoIssue.severity, severity), (SeoIssue.category, category), (SeoIssue.code, code)):
        if value:
            where.append(column == value)
    rows = issue_rows(db, *where)
    if q:
        rows = [r for r in rows if q.lower() in r["url"].lower()]
    if resolved is not None:
        rows = [r for r in rows if r["resolved"] == resolved]
    rank = {"critical": 0, "warning": 1, "recommendation": 2, "info": 3}
    rows.sort(key=lambda r: (rank[r["severity"]], r["title"], r["url"]))
    start = (page - 1) * page_size
    return {"items": rows[start : start + page_size], "total": len(rows), "page": page, "page_size": page_size}


@router.get("/issues/types", tags=["issues"])
def issue_types(crawl_id: int, db: Session = Depends(get_db)):
    need(db, CrawlJob, crawl_id)
    query = (
        select(SeoIssue.code, SeoIssue.title, SeoIssue.severity, SeoIssue.category, func.count())
        .where(SeoIssue.crawl_id == crawl_id)
        .group_by(SeoIssue.code, SeoIssue.title, SeoIssue.severity, SeoIssue.category)
    )
    return [{"code": c, "title": t, "severity": s, "category": g, "count": n} for c, t, s, g, n in db.execute(query)]


@router.get("/issues/export", tags=["issues"])
def export_issues(crawl_id: int, format: Literal["csv", "json"] = "csv", db: Session = Depends(get_db)):
    need(db, CrawlJob, crawl_id)
    rows = issue_rows(db, SeoIssue.crawl_id == crawl_id)
    content = to_csv(rows, ISSUE_FIELDS) if format == "csv" else to_json(rows)
    mime = "text/csv; charset=utf-8" if format == "csv" else "application/json"
    return Response(
        content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="openseo-issues-{crawl_id}.{format}"'}
    )


@router.patch("/issues/{issue_id}", tags=["issues"])
def update_issue(issue_id: int, body: schemas.IssuePatch, db: Session = Depends(get_db)):
    issue = need(db, SeoIssue, issue_id)
    row = db.scalar(
        select(IssueStatus).where(IssueStatus.project_id == issue.project_id, IssueStatus.fingerprint == issue.fingerprint)
    )
    if not row:
        row = IssueStatus(project_id=issue.project_id, fingerprint=issue.fingerprint, resolved=False, note="")
        db.add(row)
    if body.resolved is not None:
        row.resolved = body.resolved
    if body.note is not None:
        row.note = body.note
    db.commit()
    return issue_rows(db, SeoIssue.id == issue_id)[0]


def _sitemap_view(db: Session, job: CrawlJob) -> dict:
    entries = list(db.scalars(select(SitemapEntry).where(SitemapEntry.crawl_id == job.id).order_by(SitemapEntry.url)))
    pages = list(db.scalars(select(CrawledPage).where(CrawledPage.crawl_id == job.id).order_by(CrawledPage.url)))
    in_map = {e.url for e in entries}
    by_url = {p.url: p for p in pages}
    return {
        "files": (job.site or {}).get("sitemaps", []),
        "entries": [
            {
                "url": e.url,
                "sitemap": e.sitemap,
                "lastmod": e.lastmod,
                "status": by_url[e.url].status if e.url in by_url else None,
                "linked": e.url in by_url and by_url[e.url].source != "sitemap",
            }
            for e in entries
        ],
        # "Not discovered" means no link path from the start page led there.
        "not_discovered": [e.url for e in entries if e.url not in by_url or by_url[e.url].source == "sitemap"],
        "missing_from_sitemap": [p.url for p in pages if p.indexable and p.url not in in_map],
    }


@router.get("/sitemaps", tags=["sitemaps"])
def sitemap_for_crawl(crawl_id: int, db: Session = Depends(get_db)):
    return _sitemap_view(db, need(db, CrawlJob, crawl_id))


@router.get("/sitemaps/export", tags=["sitemaps"])
def sitemap_export(crawl_id: int, format: Literal["csv", "json"] = "csv", db: Session = Depends(get_db)):
    view = _sitemap_view(db, need(db, CrawlJob, crawl_id))
    if format == "csv":
        content, mime = to_csv(view["entries"], ["url", "sitemap", "lastmod", "status", "linked"]), "text/csv; charset=utf-8"
    else:
        content, mime = to_json(view), "application/json"
    return Response(
        content, media_type=mime, headers={"Content-Disposition": f'attachment; filename="openseo-sitemap-{crawl_id}.{format}"'}
    )


@router.post("/sitemaps", tags=["sitemaps"])
async def fetch_sitemap(body: schemas.UrlIn, request: Request):
    """Fetch and parse the sitemaps of a website without starting a crawl."""
    request.app.state.limiter.check(request)
    url = clean_url(body.url)
    async with safe_client(15, AGENTS["openseo"]) as client:
        robots = await load_robots(client, url)
        if url.rstrip("/").endswith((".xml", ".xml.gz")):
            if not robots.allowed(url, "TryoneOpenSEO"):
                raise HTTPException(422, "robots.txt does not allow fetching this URL")
            robots = parse_robots(url, f"Sitemap: {url}")
        result = await load_sitemaps(client, url, robots)
    return {
        "files": result.files,
        "total": len(result.entries),
        "entries": [{"url": u, "sitemap": s, "lastmod": m} for u, (s, m) in list(result.entries.items())[:5000]],
    }


@router.post("/structured-data", tags=["structured data"])
async def check_structured(body: schemas.UrlIn, request: Request):
    """Fetch one page (robots.txt respected) and list its structured data."""
    request.app.state.limiter.check(request)
    url = clean_url(body.url)
    async with safe_client(15, AGENTS["openseo"]) as client:
        robots = await load_robots(client, url)
        if not robots.allowed(url, "TryoneOpenSEO"):
            raise HTTPException(422, "robots.txt does not allow fetching this URL")
        res = await fetch(client, url)
        if not res.error and not robots.allowed(res.final_url, "TryoneOpenSEO"):
            raise HTTPException(422, "robots.txt does not allow fetching the redirected URL")
    if res.error or res.status != 200 or "html" not in res.content_type.lower():
        raise HTTPException(422, res.error or f"No HTML page there (status {res.status})")
    return {"url": res.final_url, **extract(res.body, res.final_url)["structured"]}


@router.get("/reports", tags=["reports"])
def reports(db: Session = Depends(get_db)):
    query = (
        select(AuditReport, CrawlJob, Project.name)
        .join(CrawlJob, AuditReport.crawl_id == CrawlJob.id)
        .join(Project, CrawlJob.project_id == Project.id)
        .order_by(AuditReport.id.desc())
        .limit(100)
    )
    return [
        {
            "id": r.id,
            "crawl_id": r.crawl_id,
            "project": name,
            "format": r.format,
            "size": r.size,
            "created_at": utc(r.created_at).isoformat(),
        }
        for r, _job, name in db.execute(query)
    ]


def _side(db: Session, job: CrawlJob) -> dict:
    issues = {r["fingerprint"]: r for r in issue_rows(db, SeoIssue.crawl_id == job.id)}
    pages = dict(db.execute(select(CrawledPage.url, CrawledPage.status).where(CrawledPage.crawl_id == job.id)).all())
    return {"issues": issues, "pages": pages, "scores": job.scores or {}}


@router.post("/comparisons", tags=["comparisons"])
def create_comparison(body: schemas.ComparisonIn, db: Session = Depends(get_db)):
    base, target = need(db, CrawlJob, body.base_crawl_id), need(db, CrawlJob, body.target_crawl_id)
    if base.id == target.id or base.project_id != target.project_id:
        raise HTTPException(422, "Choose two different audits of the same project")
    if base.status not in FINISHED or target.status not in FINISHED:
        raise HTTPException(422, "Both audits must have finished")
    result = compare(_side(db, base), _side(db, target))
    result["partial"] = base.status != "completed" or target.status != "completed"
    row = db.scalar(
        select(AuditComparison).where(AuditComparison.base_crawl_id == base.id, AuditComparison.target_crawl_id == target.id)
    )
    if row:
        row.result = result
    else:
        row = AuditComparison(base_crawl_id=base.id, target_crawl_id=target.id, result=result)
        db.add(row)
    db.commit()
    return {"id": row.id, "base_crawl_id": base.id, "target_crawl_id": target.id, **result}


@router.get("/comparisons", tags=["comparisons"])
def comparisons(db: Session = Depends(get_db)):
    return [
        {
            "id": c.id,
            "base_crawl_id": c.base_crawl_id,
            "target_crawl_id": c.target_crawl_id,
            "created_at": utc(c.created_at).isoformat(),
        }
        for c in db.scalars(select(AuditComparison).order_by(AuditComparison.id.desc()).limit(50))
    ]


@router.get("/settings", tags=["settings"])
def settings_view():
    """Server limits. Secrets and connection strings are never returned."""
    s = get_settings()
    return {
        "max_pages_limit": s.max_pages_limit,
        "max_depth_limit": s.max_depth_limit,
        "max_concurrency_limit": s.max_concurrency_limit,
        "max_concurrent_jobs": s.max_concurrent_jobs,
        "max_response_bytes": s.max_response_bytes,
        "min_delay_ms": s.min_delay_ms,
        "allowed_ports": sorted(s.ports),
        "database": s.database_url.split(":")[0],
        "auth_enabled": bool(s.api_token),
        "user_agents": AGENTS,
    }
