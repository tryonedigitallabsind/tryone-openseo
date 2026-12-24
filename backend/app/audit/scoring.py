"""Deterministic SEO health score. See docs/SCORING.md. This is not a search ranking score."""

from app.audit.checks import CATEGORIES, CHECKS, CRIT, INFO, REC, WARN

SEVERITY_WEIGHT = {CRIT: 10, WARN: 4, REC: 1, INFO: 0}
PAGE_PENALTY = {CRIT: 25, WARN: 10, REC: 3, INFO: 0}
CATEGORY_WEIGHT = {"crawlability": 25, "metadata": 20, "content": 15, "links": 20, "technical": 20}


def page_score(codes: list[str]) -> float:
    return max(0.0, 100.0 - sum(PAGE_PENALTY[CHECKS[c].severity] for c in codes))


def score(findings, total_urls: int, html_pages: int) -> dict:
    """For each check: pass rate = 1 - affected URLs / URLs it applies to.
    Category = severity-weighted mean of pass rates. Overall = category-weighted mean."""
    if not total_urls:
        return {}
    affected: dict[str, set[str]] = {}
    for f in findings:
        affected.setdefault(f.code, set()).add(f.url)
    details, categories = [], {}
    for category in CATEGORIES:
        top = bottom = 0.0
        for check in CHECKS.values():
            weight = SEVERITY_WEIGHT[check.severity]
            if check.category != category or not weight:
                continue
            url_level = category == "crawlability" or check.code == "not_https"
            applicable = total_urls if url_level else html_pages
            if not applicable:
                continue
            failed = min(len(affected.get(check.code, ())), applicable)
            top += weight * (1 - failed / applicable)
            bottom += weight
            details.append(
                {
                    "code": check.code,
                    "title": check.title,
                    "category": category,
                    "weight": weight,
                    "applicable": applicable,
                    "failed": failed,
                }
            )
        if bottom:
            # Without a single HTML page there is nothing to praise: page-based categories are omitted.
            categories[category] = round(100 * top / bottom, 1)

    def mean(names) -> float | None:
        present = [n for n in names if n in categories]
        if not present:
            return None
        return round(sum(categories[n] * CATEGORY_WEIGHT[n] for n in present) / sum(CATEGORY_WEIGHT[n] for n in present), 1)

    return {
        "overall": mean(CATEGORIES),
        "on_page": mean(["metadata", "content"]),
        "technical_seo": mean(["crawlability", "links", "technical"]),
        "crawlability": categories.get("crawlability"),
        "metadata": categories.get("metadata"),
        "content_structure": categories.get("content"),
        "link_health": categories.get("links"),
        "technical": categories.get("technical"),
        "checks": details,
    }
