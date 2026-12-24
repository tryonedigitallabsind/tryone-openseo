"""Database schema. All timestamps are stored as UTC."""

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def now() -> datetime:
    return datetime.now(UTC)


def pk() -> Mapped[int]:
    return mapped_column(Integer, primary_key=True)


def fk(target: str, **kw: Any) -> Mapped[int]:
    return mapped_column(ForeignKey(target, ondelete="CASCADE"), index=True, **kw)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), default=now, nullable=False)


class User(Base):
    """Reserved for future multi-user authentication; not used by version 1."""

    __tablename__ = "users"
    id: Mapped[int] = pk()
    email: Mapped[str] = mapped_column(String(320), unique=True)
    created_at: Mapped[datetime] = created()


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = pk()
    name: Mapped[str] = mapped_column(String(120), unique=True)
    url: Mapped[str] = mapped_column(String(2048))
    description: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = created()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    config: Mapped["CrawlConfiguration"] = relationship(cascade="all, delete-orphan", uselist=False, passive_deletes=True)
    jobs: Mapped[list["CrawlJob"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)


class CrawlConfiguration(Base):
    __tablename__ = "crawl_configurations"
    id: Mapped[int] = pk()
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), unique=True)
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class ProjectSetting(Base):
    __tablename__ = "project_settings"
    __table_args__ = (UniqueConstraint("project_id", "key"),)
    id: Mapped[int] = pk()
    project_id: Mapped[int] = fk("projects.id")
    key: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(Text)


class CrawlJob(Base):
    __tablename__ = "crawl_jobs"
    id: Mapped[int] = pk()
    project_id: Mapped[int] = fk("projects.id")
    status: Mapped[str] = mapped_column(String(16), default="queued", index=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)
    start_url: Mapped[str] = mapped_column(String(2048))
    created_at: Mapped[datetime] = created()
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pages_crawled: Mapped[int] = mapped_column(Integer, default=0)
    pages_queued: Mapped[int] = mapped_column(Integer, default=0)
    current_url: Mapped[str] = mapped_column(String(2048), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    scores: Mapped[dict] = mapped_column(JSON, default=dict)
    site: Mapped[dict] = mapped_column(JSON, default=dict)


class CrawledPage(Base):
    __tablename__ = "crawled_pages"
    __table_args__ = (UniqueConstraint("crawl_id", "url"), Index("ix_pages_crawl_status", "crawl_id", "status"))
    id: Mapped[int] = pk()
    crawl_id: Mapped[int] = fk("crawl_jobs.id")
    url: Mapped[str] = mapped_column(String(2048))
    final_url: Mapped[str] = mapped_column(String(2048), default="")
    status: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str] = mapped_column(String(300), default="")
    content_type: Mapped[str] = mapped_column(String(200), default="")
    size: Mapped[int] = mapped_column(Integer, default=0)
    response_ms: Mapped[int] = mapped_column(Integer, default=0)
    depth: Mapped[int | None] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(16), default="link")
    is_html: Mapped[bool] = mapped_column(Boolean, default=False)
    indexable: Mapped[bool] = mapped_column(Boolean, default=False)
    score: Mapped[float | None] = mapped_column(Float)
    redirects: Mapped[list] = mapped_column(JSON, default=list)
    headers: Mapped[dict] = mapped_column(JSON, default=dict)
    fetched_at: Mapped[datetime] = created()
    meta: Mapped["PageMetadata"] = relationship(cascade="all, delete-orphan", uselist=False, passive_deletes=True, lazy="joined")


class PageMetadata(Base):
    __tablename__ = "page_metadata"
    id: Mapped[int] = pk()
    page_id: Mapped[int] = mapped_column(ForeignKey("crawled_pages.id", ondelete="CASCADE"), unique=True)
    title: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    h1: Mapped[str] = mapped_column(Text, default="")
    canonical: Mapped[str] = mapped_column(String(2048), default="")
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    internal_links: Mapped[int] = mapped_column(Integer, default=0)
    external_links: Mapped[int] = mapped_column(Integer, default=0)
    image_count: Mapped[int] = mapped_column(Integer, default=0)
    data: Mapped[dict] = mapped_column(JSON, default=dict)


class DiscoveredLink(Base):
    __tablename__ = "discovered_links"
    id: Mapped[int] = pk()
    crawl_id: Mapped[int] = fk("crawl_jobs.id")
    source_url: Mapped[str] = mapped_column(String(2048))
    target_url: Mapped[str] = mapped_column(String(2048))
    anchor: Mapped[str] = mapped_column(String(300), default="")
    internal: Mapped[bool] = mapped_column(Boolean, default=True)
    nofollow: Mapped[bool] = mapped_column(Boolean, default=False)


class SeoIssue(Base):
    __tablename__ = "seo_issues"
    __table_args__ = (UniqueConstraint("crawl_id", "fingerprint"), Index("ix_issues_crawl_severity", "crawl_id", "severity"))
    id: Mapped[int] = pk()
    crawl_id: Mapped[int] = fk("crawl_jobs.id")
    project_id: Mapped[int] = fk("projects.id")
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    code: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(16))
    category: Mapped[str] = mapped_column(String(32))
    kind: Mapped[str] = mapped_column(String(32))
    url: Mapped[str] = mapped_column(String(2048))
    explanation: Mapped[str] = mapped_column(Text)
    why: Mapped[str] = mapped_column(Text)
    fix: Mapped[str] = mapped_column(Text)
    detected_at: Mapped[datetime] = created()


class IssueStatus(Base):
    """Resolved state and notes. Keyed by fingerprint so they survive re-crawls."""

    __tablename__ = "issue_status"
    __table_args__ = (UniqueConstraint("project_id", "fingerprint"),)
    id: Mapped[int] = pk()
    project_id: Mapped[int] = fk("projects.id")
    fingerprint: Mapped[str] = mapped_column(String(64))
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    note: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class SitemapEntry(Base):
    __tablename__ = "sitemap_entries"
    __table_args__ = (UniqueConstraint("crawl_id", "url"),)
    id: Mapped[int] = pk()
    crawl_id: Mapped[int] = fk("crawl_jobs.id")
    url: Mapped[str] = mapped_column(String(2048))
    sitemap: Mapped[str] = mapped_column(String(2048))
    lastmod: Mapped[str] = mapped_column(String(64), default="")


class AuditReport(Base):
    """Log of generated reports."""

    __tablename__ = "audit_reports"
    id: Mapped[int] = pk()
    crawl_id: Mapped[int] = fk("crawl_jobs.id")
    format: Mapped[str] = mapped_column(String(8))
    size: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = created()


class AuditComparison(Base):
    __tablename__ = "audit_comparisons"
    __table_args__ = (UniqueConstraint("base_crawl_id", "target_crawl_id"),)
    id: Mapped[int] = pk()
    base_crawl_id: Mapped[int] = fk("crawl_jobs.id")
    target_crawl_id: Mapped[int] = fk("crawl_jobs.id")
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = created()
