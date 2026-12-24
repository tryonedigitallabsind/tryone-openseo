import csv
import io
import time

from conftest import FAST, wait_for


def issues_of(client, crawl_id):
    return client.get(f"/api/crawls/{crawl_id}/issues").json()


def has(issues, code, suffix):
    return any(i["code"] == code and i["url"].endswith(suffix) for i in issues)


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok" and body["database"] == "ok"


def test_crawl_finds_the_planted_problems(client, audit):
    issues = issues_of(client, audit["crawl"]["id"])
    for code, suffix in [
        ("http_4xx", "/missing"),
        ("http_5xx", "/server-error"),
        ("redirect_chain", "/hop-1"),
        ("redirect_loop", "/loop-a"),
        ("noindex", "/hidden"),
        ("blocked_by_robots", "/private/area"),
        ("title_missing", "/bare"),
        ("title_duplicate", "/dup-one"),
        ("title_duplicate", "/dup-two"),
        ("description_duplicate", "/dup-one"),
        ("description_missing", "/services"),
        ("h1_missing", "/services"),
        ("heading_skip", "/services"),
        ("img_alt_missing", "/"),
        ("empty_anchor", "/"),
        ("broken_internal", "/"),
        ("broken_external", "/"),
        ("jsonld_error", "/schema"),
        ("schema_props", "/schema"),
        ("orphan", "/lonely"),
        ("sitemap_bad_url", "/missing"),
        ("not_in_sitemap", "/dup-one"),
        ("link_redirect", "/"),
    ]:
        assert has(issues, code, suffix), f"expected {code} on {suffix}"
    broken = next(i for i in issues if i["code"] == "broken_internal" and i["url"].endswith("/"))
    assert "/missing" in broken["explanation"] and "/server-error" in broken["explanation"]
    external = next(i for i in issues if i["code"] == "broken_external")
    assert "/gone" in external["explanation"] and "/ok " not in external["explanation"]


def test_results_are_stored(client, audit):
    crawl_id = audit["crawl"]["id"]
    body = client.get(f"/api/crawls/{crawl_id}/summary").json()
    assert body["summary"]["urls"] >= 14 and body["summary"]["critical_urls"] >= 3
    assert 0 < body["scores"]["overall"] < 100
    assert body["robots_blocked"] and body["site"]["sitemaps"][0]["count"] == 5
    urls = {p["url"] for p in client.get(f"/api/crawls/{crawl_id}/pages?page_size=200").json()["items"]}
    assert not any("/private/" in u for u in urls)


def test_page_explorer_filters_sorting_and_detail(client, audit):
    base = f"/api/crawls/{audit['crawl']['id']}/pages"
    assert {p["status"] for p in client.get(base + "?status=4xx").json()["items"]} == {404}
    assert {p["status"] for p in client.get(base + "?status=3xx").json()["items"]} <= {301, 302}
    first = client.get(base + "?page_size=3&sort=score&order=asc").json()
    assert len(first["items"]) == 3 and first["total"] > 3
    assert first["items"][0]["score"] <= first["items"][2]["score"]
    found = client.get(base + "?q=dup-").json()
    assert found["total"] == 2
    detail = client.get(f"{base}/{found['items'][0]['id']}").json()
    assert detail["linked_from"] and detail["issues"] and detail["links"]
    assert client.get(base + "?sort=password").status_code == 422
    assert client.get(base + "?q=%25").json()["total"] == 0


def test_issue_filters_status_and_persistence(client, audit):
    crawl_id = audit["crawl"]["id"]
    critical = client.get(f"/api/issues?crawl_id={crawl_id}&severity=critical").json()
    assert critical["total"] and all(i["severity"] == "critical" for i in critical["items"])
    target = critical["items"][0]
    saved = client.patch(f"/api/issues/{target['id']}", json={"resolved": True, "note": "fixed in code"}).json()
    assert saved["resolved"] and saved["note"] == "fixed in code"
    done = client.get(f"/api/issues?crawl_id={crawl_id}&resolved=true").json()
    assert [i["id"] for i in done["items"]] == [target["id"]]
    assert client.get(f"/api/issues/types?crawl_id={crawl_id}").json()


def test_sitemap_view(client, audit):
    view = client.get(f"/api/sitemaps?crawl_id={audit['crawl']['id']}").json()
    assert len(view["entries"]) == 5
    assert any(u.endswith("/lonely") for u in view["not_discovered"])
    assert any(u.endswith("/dup-one") for u in view["missing_from_sitemap"])
    assert client.get(f"/api/sitemaps/export?crawl_id={audit['crawl']['id']}").text.count("\n") == 6


def test_reports(client, audit):
    crawl_id = audit["crawl"]["id"]
    pdf = client.get(f"/api/crawls/{crawl_id}/report?format=pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    rows = list(csv.DictReader(io.StringIO(client.get(f"/api/crawls/{crawl_id}/report?format=csv").content.decode("utf-8-sig"))))
    assert len(rows) == len(issues_of(client, crawl_id))
    data = client.get(f"/api/crawls/{crawl_id}/report?format=json").json()
    assert data["pages"] and data["issues"] and data["scores"]["overall"]
    assert {r["format"] for r in client.get("/api/reports").json()} >= {"pdf", "csv", "json"}


def test_dashboard_uses_stored_data(client, audit):
    body = client.get("/api/dashboard").json()
    mine = next(p for p in body["projects"] if p["id"] == audit["project"]["id"])
    assert mine["urls"] > 0 and body["average_score"] is not None and body["history"]


def test_second_audit_and_comparison(client, audit):
    project = audit["project"]["id"]
    second = client.post(f"/api/projects/{project}/crawl", json={**FAST, "exclude": ["/dup-"]}).json()
    assert wait_for(client, second["id"])["status"] == "completed"
    result = client.post("/api/comparisons", json={"base_crawl_id": audit["crawl"]["id"], "target_crawl_id": second["id"]}).json()
    assert result["persistent"] and result["urls"]["removed"]
    assert any(i["url"].endswith("/dup-one") for i in result["not_rechecked"])
    assert not any("/dup-" in i["url"] for i in result["resolved"])
    # The note made on the first audit follows the issue into the second one.
    assert any(i["resolved"] for i in issues_of(client, second["id"]))
    assert client.get("/api/comparisons").json()


def test_limits_are_respected(client, audit):
    project = audit["project"]["id"]
    crawl = client.post(f"/api/projects/{project}/crawl", json={**FAST, "max_pages": 3, "check_external": False}).json()
    assert wait_for(client, crawl["id"])["pages_crawled"] == 3
    assert not any(i["code"] == "orphan" for i in issues_of(client, crawl["id"]))


def test_cancellation(client, audit):
    project = audit["project"]["id"]
    crawl = client.post(f"/api/projects/{project}/crawl", json={**FAST, "delay_ms": 1000, "concurrency": 1}).json()
    assert client.post(f"/api/projects/{project}/crawl", json=FAST).status_code == 409
    time.sleep(1.5)
    assert client.delete(f"/api/projects/{project}").status_code == 409
    assert client.post(f"/api/crawls/{crawl['id']}/cancel", json={}).status_code == 200
    done = wait_for(client, crawl["id"])
    assert done["status"] == "cancelled" and done["pages_crawled"] < 10 and done["finished_at"]
    assert client.post(f"/api/crawls/{crawl['id']}/cancel", json={}).status_code == 409
    # A partial crawl must not replace the project's current figures.
    current = next(p for p in client.get("/api/dashboard").json()["projects"] if p["id"] == project)
    assert current["crawl_id"] != crawl["id"]
    events = client.get(f"/api/crawls/{crawl['id']}/events").text
    assert events.startswith("data: ") and '"cancelled"' in events


def test_unreachable_site_fails_clearly(client, monkeypatch):
    from app.security import netguard

    async def nowhere(host, port):
        raise netguard.BlockedURL(f"{host} resolves to a private or reserved address")

    monkeypatch.setattr(netguard, "resolve_safe", nowhere)
    project = client.post("/api/projects", json={"name": "Nowhere", "url": "nowhere.example"}).json()
    assert project["url"] == "https://nowhere.example/"
    crawl = client.post(f"/api/projects/{project['id']}/crawl", json=FAST).json()
    done = wait_for(client, crawl["id"])
    assert done["status"] == "failed" and "private or reserved" in done["error"]
    assert client.get(f"/api/crawls/{crawl['id']}/report").status_code == 409


def test_project_validation_and_crud(client):
    for url in ("http://127.0.0.1:9/", "http://localhost/", "file:///etc/passwd", "http://a:b@example.com/"):
        assert client.post("/api/projects", json={"name": "bad " + url, "url": url}).status_code == 422, url
    assert client.post("/api/projects", json={"name": "", "url": "example.com"}).status_code == 422
    assert client.post("/api/projects", json={"name": "x", "url": "example.com", "extra": 1}).status_code == 422
    made = client.post(
        "/api/projects",
        json={"name": "Crud", "url": "example.com", "prepared_for": "Acme", "config": {"max_pages": 99999, "concurrency": 32}},
    ).json()
    assert made["config"]["max_pages"] == 2000 and made["config"]["concurrency"] == 8 and made["prepared_for"] == "Acme"
    assert client.post("/api/projects", json={"name": "Crud", "url": "example.com"}).status_code == 409
    changed = client.patch(f"/api/projects/{made['id']}", json={"description": "new"}).json()
    assert changed["description"] == "new" and changed["name"] == "Crud"
    assert client.delete(f"/api/projects/{made['id']}").status_code == 204
    assert client.get(f"/api/projects/{made['id']}").status_code == 404


def test_deleting_a_project_removes_its_data(client, site):
    from sqlalchemy import func, select

    from app.db import SessionLocal
    from app.models import CrawledPage, CrawlJob, SeoIssue

    project = client.post("/api/projects", json={"name": "Temporary", "url": site}).json()
    crawl = client.post(f"/api/projects/{project['id']}/crawl", json={**FAST, "max_pages": 2}).json()
    wait_for(client, crawl["id"])
    assert client.delete(f"/api/projects/{project['id']}").status_code == 204
    with SessionLocal() as db:
        for model, column in ((CrawlJob, CrawlJob.id), (CrawledPage, CrawledPage.crawl_id), (SeoIssue, SeoIssue.crawl_id)):
            assert db.scalar(select(func.count()).select_from(model).where(column == crawl["id"])) == 0


def test_single_url_tools(client, site):
    data = client.post("/api/structured-data", json={"url": site + "/schema"}).json()
    assert data["items"][0]["type"] == "Organization" and data["errors"]
    assert client.post("/api/structured-data", json={"url": site + "/private/area"}).status_code == 422
    assert client.post("/api/sitemaps", json={"url": site}).json()["total"] == 5


def test_request_protection(client):
    assert client.post("/api/projects", content="name=x", headers={"Content-Type": "text/plain"}).status_code == 415
    assert client.get("/api/health", headers={"Host": "attacker.example"}).status_code == 400
    assert "access-control-allow-origin" not in client.get("/api/health", headers={"Origin": "https://x.example"}).headers
    settings = client.get("/api/settings").json()
    assert "database_url" not in settings and "api_token" not in settings


def test_api_token(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "api_token", "s3cret-token")
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/projects", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/projects", headers={"Authorization": "Bearer s3cret-token"}).status_code == 200
    assert client.get("/api/health").status_code == 200


def test_rate_limit(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "rate_limit_per_minute", 0)
    assert client.post("/api/sitemaps", json={"url": "example.com"}).status_code == 429


def test_recovery_after_restart(client, audit):
    from app.db import SessionLocal
    from app.main import app
    from app.models import CrawlJob

    with SessionLocal() as db, db.begin():
        job = CrawlJob(
            project_id=audit["project"]["id"], status="running", start_url=audit["project"]["url"], config={"max_pages": 10}
        )
        db.add(job)
        db.flush()
        job_id = job.id
    assert app.state.manager.recover() == 1
    assert client.get(f"/api/crawls/{job_id}").json()["status"] == "interrupted"
