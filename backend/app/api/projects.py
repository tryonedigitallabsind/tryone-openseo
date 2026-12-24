from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import schemas
from app.api.common import ACTIVE, crawl_out, get_db, need, project_out
from app.config import get_settings
from app.crawler.engine import start_url_of
from app.models import CrawlConfiguration, CrawlJob, Project, ProjectSetting
from app.security.netguard import BlockedURL, check_url

router = APIRouter(prefix="/api/projects", tags=["projects"])


def clean_url(value: str) -> str:
    try:
        return check_url(start_url_of(value))
    except (ValueError, BlockedURL) as exc:
        raise HTTPException(422, f"Website URL rejected: {exc}") from exc


def clamp(config: dict) -> dict:
    s = get_settings()
    config["max_pages"] = min(config["max_pages"], s.max_pages_limit)
    config["max_depth"] = min(config["max_depth"], s.max_depth_limit)
    config["concurrency"] = min(config["concurrency"], s.max_concurrency_limit)
    config["delay_ms"] = max(config["delay_ms"], s.min_delay_ms)
    return config


def set_prepared_for(db: Session, project_id: int, value: str) -> None:
    row = db.scalar(select(ProjectSetting).where(ProjectSetting.project_id == project_id, ProjectSetting.key == "prepared_for"))
    if row:
        row.value = value
    else:
        db.add(ProjectSetting(project_id=project_id, key="prepared_for", value=value))


def commit_unique(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A project with this name already exists") from exc


@router.get("", response_model=list[schemas.ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return [project_out(db, p) for p in db.scalars(select(Project).order_by(Project.id.desc()))]


@router.post("", response_model=schemas.ProjectOut, status_code=201)
def create_project(body: schemas.ProjectIn, db: Session = Depends(get_db)):
    project = Project(
        name=body.name,
        url=clean_url(body.url),
        description=body.description,
        config=CrawlConfiguration(data=clamp(body.config.model_dump())),
    )
    db.add(project)
    commit_unique(db)
    set_prepared_for(db, project.id, body.prepared_for)
    db.commit()
    return project_out(db, project)


@router.get("/{project_id}", response_model=schemas.ProjectOut)
def get_project(project_id: int, db: Session = Depends(get_db)):
    return project_out(db, need(db, Project, project_id))


@router.patch("/{project_id}", response_model=schemas.ProjectOut)
def update_project(project_id: int, body: schemas.ProjectPatch, db: Session = Depends(get_db)):
    project = need(db, Project, project_id)
    if body.name is not None:
        project.name = body.name
    if body.url is not None:
        project.url = clean_url(body.url)
    if body.description is not None:
        project.description = body.description
    if body.config is not None:
        project.config.data = clamp(body.config.model_dump())
    commit_unique(db)
    if body.prepared_for is not None:
        set_prepared_for(db, project.id, body.prepared_for)
        db.commit()
    return project_out(db, project)


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    project = need(db, Project, project_id)
    if any(j.status in ACTIVE for j in project.jobs):
        raise HTTPException(409, "Cancel the running crawl before deleting this project")
    db.delete(project)
    db.commit()


@router.post("/{project_id}/crawl", response_model=schemas.CrawlOut, status_code=202)
async def start_crawl(
    project_id: int, request: Request, config: schemas.CrawlConfig | None = None, db: Session = Depends(get_db)
):
    request.app.state.limiter.check(request)
    project = need(db, Project, project_id)
    manager = request.app.state.manager
    if db.scalar(select(CrawlJob.id).where(CrawlJob.project_id == project.id, CrawlJob.status.in_(ACTIVE))):
        raise HTTPException(409, "This project already has a crawl in progress")
    from app.crawler.manager import TooManyJobs

    try:
        manager.ensure_capacity()
    except TooManyJobs as exc:
        raise HTTPException(429, str(exc)) from exc
    data = clamp(config.model_dump() if config else {**schemas.CrawlConfig().model_dump(), **project.config.data})
    job = CrawlJob(project_id=project.id, config=data, start_url=clean_url(project.url))
    db.add(job)
    db.commit()
    manager.start(job.id)
    return crawl_out(job, project.name)
