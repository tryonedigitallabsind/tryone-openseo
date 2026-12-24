from app.audit.analyze import page_findings, site_findings
from app.audit.checks import CHECKS
from app.audit.compare import compare
from app.audit.extract import extract
from app.audit.scoring import page_score, score
from app.reports.export import safe_cell, to_csv
from app.reports.pdf import build_pdf


def page(url, html, status=200, **extra):
    is_html = status == 200
    return {
        "url": url,
        "final_url": url,
        "status": status,
        "error": "",
        "content_type": "text/html; charset=utf-8",
        "size": len(html),
        "response_ms": 20,
        "depth": 1,
        "source": "link",
        "is_html": is_html,
        "redirects": [],
        "headers": {},
        "data": extract(html.encode(), url) if is_html else {},
        **extra,
    }


BAD = "<html><body><h1>a</h1><h1>b</h1><img src=x></body></html>"


def codes(findings):
    return {f.code for f in findings}


def test_page_checks_find_real_problems():
    found = codes(page_findings(page("https://e.com/A_b", BAD)))
    assert {
        "title_missing",
        "description_missing",
        "h1_multiple",
        "img_alt_missing",
        "canonical_missing",
        "viewport_missing",
        "lang_missing",
        "url_structure",
        "header_hsts",
        "thin_content",
    } <= found
    assert "h1_missing" not in found and "not_https" not in found


def test_duplicates_and_broken_links():
    a = page("https://e.com/", '<title>Same title here now</title><a href="/b">b</a><a href="/gone">g</a>')
    b = page("https://e.com/b", "<title>Same title here now</title>")
    gone = page("https://e.com/gone", "", status=404)
    found = site_findings([a, b, gone], {"start_url": "https://e.com/"}, set(), {})
    assert {(f.code, f.url) for f in found} >= {
        ("title_duplicate", "https://e.com/"),
        ("title_duplicate", "https://e.com/b"),
        ("broken_internal", "https://e.com/"),
    }


def test_score_is_deterministic_and_bounded():
    pages = [page("https://e.com/", BAD)]
    findings = page_findings(pages[0])
    first, second = score(findings, 1, 1), score(list(reversed(findings)), 1, 1)
    assert first == second and 0 <= first["overall"] < 100
    assert score([], 1, 1)["overall"] == 100
    assert score([], 0, 0) == {}
    assert page_score([]) == 100 and page_score(["title_missing"] * 10) == 0


def test_every_check_is_complete():
    for check in CHECKS.values():
        assert check.title and check.why and check.fix and check.kind in ("observation", "best practice")


def issue(code, url, severity="warning"):
    return {"code": code, "url": url, "severity": severity}


def test_comparison():
    base = {
        "issues": {"1": issue("a", "u1"), "2": issue("b", "u2"), "3": issue("c", "u3")},
        "pages": {"u1": 200, "u2": 200, "u3": 200},
        "scores": {"overall": 70.0},
    }
    target = {
        "issues": {"2": issue("b", "u2"), "4": issue("d", "u1", "critical")},
        "pages": {"u1": 404, "u2": 200},
        "scores": {"overall": 80.0},
    }
    result = compare(base, target)
    assert [i["code"] for i in result["new"]] == ["d"]
    assert [i["code"] for i in result["resolved"]] == ["a"]
    assert [i["code"] for i in result["persistent"]] == ["b"]
    assert [i["code"] for i in result["not_rechecked"]] == ["c"]
    assert result["status_changes"] == [{"url": "u1", "before": 200, "after": 404}]
    assert result["scores"]["overall"]["change"] == 10.0


def test_csv_formula_injection_is_neutralised():
    for value in ("=1+1", "+1", "-1", "@SUM(A1)", "\t=1"):
        assert safe_cell(value).startswith("'")
    assert b"'=HYPERLINK" in to_csv([{"title": '=HYPERLINK("x")'}], ["title"])


def test_pdf_with_hostile_and_long_text():
    nasty = "<script>alert(1)</script> & <b> é ₹ " + "x" * 3000
    issues = [
        {
            "severity": s,
            "code": f"c{i}",
            "title": nasty[:80],
            "kind": "observation",
            "why": nasty,
            "fix": nasty,
            "url": "https://e.com/" + "a" * 500,
            "explanation": nasty,
            "resolved": i % 2 == 0,
        }
        for i, s in enumerate(["critical", "warning", "recommendation", "info"] * 10)
    ]
    pdf = build_pdf(
        {
            "project": {"name": nasty[:120], "description": nasty[:2000]},
            "prepared_for": "A & B",
            "start_url": "https://e.com/",
            "audit_date": "today",
            "status": "completed",
            "summary": {"URLs checked": 1},
            "scores": {"overall": 50},
            "issues": issues,
        }
    )
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000
