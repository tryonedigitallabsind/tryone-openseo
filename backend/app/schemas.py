from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CrawlConfig(BaseModel):
    """Defaults are deliberately polite."""

    model_config = ConfigDict(extra="forbid")
    max_pages: int = Field(default=100, ge=1, le=100_000)
    max_depth: int = Field(default=5, ge=0, le=100)
    timeout: int = Field(default=15, ge=2, le=60, description="Seconds per request")
    delay_ms: int = Field(default=500, ge=0, le=60_000)
    concurrency: int = Field(default=2, ge=1, le=32)
    include: list[str] = Field(default_factory=list, max_length=30)
    exclude: list[str] = Field(default_factory=list, max_length=30)
    user_agent: Literal["openseo", "openseo-mobile"] = "openseo"
    respect_robots: bool = True
    check_external: bool = True

    @field_validator("include", "exclude")
    @classmethod
    def _patterns(cls, value: list[str]) -> list[str]:
        cleaned = [v.strip() for v in value if v.strip()]
        if any(len(v) > 200 or v.count("*") > 5 for v in cleaned):
            raise ValueError("Each pattern may be up to 200 characters with at most 5 wildcards")
        return cleaned


class ProjectIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=3, max_length=2048)
    description: str = Field("", max_length=2000)
    prepared_for: str = Field("", max_length=120)
    config: CrawlConfig = Field(default_factory=CrawlConfig)


class ProjectPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(None, min_length=1, max_length=120)
    url: str | None = Field(None, min_length=3, max_length=2048)
    description: str | None = Field(None, max_length=2000)
    prepared_for: str | None = Field(None, max_length=120)
    config: CrawlConfig | None = None


class IssuePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resolved: bool | None = None
    note: str | None = Field(None, max_length=2000)


class UrlIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    url: str = Field(min_length=3, max_length=2048)


class ComparisonIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    base_crawl_id: int
    target_crawl_id: int


class Health(BaseModel):
    status: str
    database: str
    version: str


class ProjectOut(BaseModel):
    id: int
    name: str
    url: str
    description: str
    prepared_for: str
    config: CrawlConfig
    created_at: datetime
    updated_at: datetime
    crawl_count: int
    last_crawl: "CrawlOut | None" = None


class CrawlOut(BaseModel):
    id: int
    project_id: int
    project_name: str
    status: str
    start_url: str
    config: dict
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    pages_crawled: int
    pages_queued: int
    current_url: str
    error: str
    score: float | None


class Page(BaseModel):
    items: list[dict]
    total: int
    page: int
    page_size: int
