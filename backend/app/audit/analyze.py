"""Runs the checks over the pages of one crawl. Pure functions: no network, no database."""

import re
from collections import defaultdict
from urllib.parse import urlsplit

from app.audit.checks import Finding

HREFLANG = re.compile(r"^(x-default|[a-z]{2,3}(-[A-Za-z]{4})?(-([A-Z]{2}|[a-z]{2}|\d{3}))?)$")


def _short(items, limit=5) -> str:
    items = list(dict.fromkeys(items))
    return ", ".join(items[:limit]) + (f" and {len(items) - limit} more" if len(items) > limit else "")


def is_ok_html(page: dict) -> bool:
    return page["status"] == 200 and not page["error"] and page["is_html"] and not page["redirects"]


def is_indexable(page: dict) -> bool:
    if not is_ok_html(page):
        return False
    directives = f"{page['data'].get('robots', '')},{page['headers'].get('x-robots-tag', '').lower()}"
    parts = {p.strip() for p in directives.split(",")}
    if parts & {"noindex", "none"}:
        return False
    canonical = page["data"].get("canonical")
    return not canonical or canonical == page["url"]


def page_findings(page: dict) -> list[Finding]:
    out: list[Finding] = []
    url, d = page["url"], page["data"]

    def add(code: str, text: str) -> None:
        out.append(Finding(code, url, text))

    if page["redirects"]:
        hops = " -> ".join([page["redirects"][0]["from"]] + [r["to"] for r in page["redirects"]])
        if page.get("loop"):
            add("redirect_loop", f"Loop: {hops}")
        elif len(page["redirects"]) > 1:
            add("redirect_chain", f"{len(page['redirects'])} hops: {hops}")
    if page["error"] and not page.get("loop"):
        add("fetch_failed", page["error"])
    elif 400 <= page["status"] < 500:
        add("http_4xx", f"The server answered {page['status']}.")
    elif page["status"] >= 500:
        add("http_5xx", f"The server answered {page['status']}.")
    if not is_ok_html(page):
        return out

    headers = page["headers"]
    directives = {p.strip() for p in f"{d['robots']},{headers.get('x-robots-tag', '').lower()}".split(",")}
    if directives & {"noindex", "none"}:
        add("noindex", "A meta robots tag or X-Robots-Tag header contains noindex.")
    if not d["canonicals"]:
        add("canonical_missing", "No rel=canonical link.")
    elif len(set(d["canonicals"])) > 1:
        add("canonical_multiple", f"Found: {_short(d['canonicals'])}")
    elif d["canonical"] != url:
        add("canonical_other", f"Canonical is {d['canonical']}")

    if not d["title"]:
        add("title_missing", "The page has no title text.")
    elif not 15 <= len(d["title"]) <= 60:
        add("title_length", f"Title is {len(d['title'])} characters: {d['title'][:120]}")
    if len(d["titles"]) > 1:
        add("title_multiple", f"{len(d['titles'])} title tags found.")
    if not d["description"]:
        add("description_missing", "No meta description.")
    elif not 50 <= len(d["description"]) <= 160:
        add("description_length", f"Description is {len(d['description'])} characters.")
    if not d["viewport"]:
        add("viewport_missing", "No meta viewport tag.")
    if not d["lang"]:
        add("lang_missing", "The html element has no lang attribute.")
    missing_og = [k for k in ("title", "description", "image") if not d["og"][k]]
    if missing_og:
        add("og_missing", "Missing: " + ", ".join(f"og:{k}" for k in missing_og))
    if not d["twitter"]["card"]:
        add("twitter_missing", "No twitter:card tag.")

    if not d["h1"]:
        add("h1_missing", "No H1 element.")
    elif len(d["h1"]) > 1:
        add("h1_multiple", f"{len(d['h1'])} H1 elements: {_short(d['h1'], 3)}")
    levels = [level for level, _ in d["headings"]]
    skips = [f"H{a} to H{b}" for a, b in zip([0, *levels], levels, strict=False) if b > a + 1]
    if skips:
        add("heading_skip", f"Skipped: {_short(skips)}")
    no_alt = [i["src"] or "(no src)" for i in d["images"] if i["alt"] is None]
    if no_alt:
        add("img_alt_missing", f"{len(no_alt)} image(s): {_short(no_alt, 3)}")
    if d["word_count"] < 100:
        add("thin_content", f"{d['word_count']} words of visible text.")
    path = urlsplit(url).path
    if len(url) > 115 or "_" in path or any(c.isupper() for c in re.sub(r"%[0-9A-F]{2}", "", path)):
        add("url_structure", "Over 115 characters, or the path has underscores or capital letters.")
    structured = d["structured"]
    if structured["errors"]:
        add("jsonld_error", _short(structured["errors"], 3))
    if not structured["items"] and not structured["errors"]:
        add("structured_missing", "No JSON-LD, Microdata or RDFa found.")
    gaps = [f"{i['type']}: {', '.join(i['missing'])}" for i in structured["items"] if i["missing"]]
    if gaps:
        add("schema_props", _short(gaps, 3))

    empty = [link["url"] for link in d["links"] if not link["anchor"]]
    if empty:
        add("empty_anchor", f"{len(empty)} link(s) without text: {_short(empty, 3)}")
    nofollow = [link["url"] for link in d["links"] if link["internal"] and link["nofollow"]]
    if nofollow:
        add("nofollow_internal", _short(nofollow))

    if url.startswith("http://"):
        add("not_https", "The final URL uses http.")
    else:
        if "strict-transport-security" not in headers:
            add("header_hsts", "Header not sent.")
        if d["mixed"]:
            add("mixed_content", f"HTTP resources: {_short(d['mixed'], 3)}")
    if headers.get("x-content-type-options", "").lower() != "nosniff":
        add("header_nosniff", "Header not sent with value nosniff.")
    if "content-security-policy" not in headers:
        add("header_csp", "Header not sent.")
    if "referrer-policy" not in headers:
        add("header_referrer", "Header not sent.")
    if page["response_ms"] > 1500:
        add("slow_response", f"{page['response_ms']} ms")
    if page["size"] > 500_000:
        add("large_page", f"{page['size'] // 1024} KB of HTML")
    if "charset" not in page["content_type"].lower():
        add("charset_missing", f"Content-Type: {page['content_type'] or '(none)'}")
    if d["hreflang"]:
        bad = [h["lang"] for h in d["hreflang"] if not HREFLANG.match(h["lang"])]
        if bad:
            add("hreflang_invalid", f"Invalid: {_short(bad)}")
        if url not in [h["url"] for h in d["hreflang"]]:
            add("hreflang_no_self", "No entry points to this URL.")
    if d["pagination"]:
        add("pagination", ", ".join(f"{k}: {v}" for k, v in d["pagination"].items()))
    return out


def site_findings(pages: list[dict], site: dict, sitemap_urls: set[str], link_status: dict[str, int]) -> list[Finding]:
    """Checks that need more than one page. `link_status` holds external link results (0 = unreachable)."""
    out: list[Finding] = []
    start = site["start_url"]
    by_url = {p["url"]: p for p in pages}

    def add(code: str, url: str, text: str) -> None:
        out.append(Finding(code, url, text))

    robots = site.get("robots", {})
    if robots.get("status", 0) >= 500:
        add("robots_error", robots["url"], f"robots.txt answered {robots['status']}.")
    elif robots.get("status") in (404, 410):
        add("robots_missing", robots["url"], f"robots.txt answered {robots['status']}.")
    files = site.get("sitemaps", [])
    for f in files:
        if f["error"] and f["status"] == 200:
            add("sitemap_invalid", f["url"], f["error"])
    if files and not any(f["type"] for f in files) and not any(f["status"] == 200 for f in files):
        add("sitemap_missing", files[0]["url"], f"Answered {files[0]['status'] or files[0]['error']}.")
    for url in site.get("robots_blocked", []):
        add("blocked_by_robots", url, "A robots.txt rule disallows this URL.")

    good = [p for p in pages if is_ok_html(p)]
    for code, key in (
        ("title_duplicate", "title"),
        ("description_duplicate", "description"),
        ("duplicate_content", "content_hash"),
    ):
        groups: dict[str, list[str]] = defaultdict(list)
        for p in good:
            value = p["data"].get(key)
            # A page that canonicalises elsewhere is already a declared duplicate.
            if value and p["data"].get("canonical") in ("", p["url"]):
                groups[value.lower()].append(p["url"])
        for urls in groups.values():
            if len(urls) > 1:
                for url in urls:
                    add(code, url, f"Shared with: {_short(u for u in urls if u != url)}")

    inlinks: set[str] = set()
    for p in good:
        broken_int, broken_ext, via_redirect = [], [], []
        for link in p["data"]["links"]:
            target = link["url"]
            if target != p["url"]:
                inlinks.add(target)
            seen = by_url.get(target)
            if link["internal"] and seen:
                final = seen["redirects"][-1].get("final_status", 0) if seen["redirects"] else 0
                if seen["status"] >= 400 or final >= 400 or (seen["error"] and not seen["error"].startswith("Blocked")):
                    broken_int.append(f"{target} ({seen['error'] or (final if final >= 400 else seen['status'])})")
                elif seen["redirects"]:
                    via_redirect.append(target)
            elif not link["internal"] and target in link_status:
                answer = link_status[target]
                # 401/403/429 usually mean "not for bots", not "broken".
                if answer == 0 or (answer >= 400 and answer not in (401, 403, 405, 429, 999)):
                    broken_ext.append(f"{target} ({answer or 'unreachable'})")
        if broken_int:
            add("broken_internal", p["url"], _short(broken_int))
        if broken_ext:
            add("broken_external", p["url"], _short(broken_ext))
        if via_redirect:
            add("link_redirect", p["url"], _short(via_redirect))
        canonical = p["data"]["canonical"]
        preferred = by_url.get(canonical)
        if canonical and canonical != p["url"] and preferred and (preferred["status"] != 200 or preferred["redirects"]):
            add("canonical_broken", p["url"], f"{canonical} answered {preferred['status'] or preferred['error']}.")
        for h in p["data"]["hreflang"]:
            other = by_url.get(h["url"])
            if (
                other
                and h["url"] != p["url"]
                and is_ok_html(other)
                and p["url"] not in [x["url"] for x in other["data"]["hreflang"]]
            ):
                add("hreflang_no_return", p["url"], f"{h['url']} does not link back.")
                break
        if p["depth"] is not None and p["depth"] > 4:
            add("deep_page", p["url"], f"Depth {p['depth']}.")
        if sitemap_urls and is_indexable(p) and p["url"] not in sitemap_urls:
            add("not_in_sitemap", p["url"], "Not listed in any sitemap read.")

    for url in sitemap_urls:
        entry = by_url.get(url)
        if entry and (entry["status"] != 200 or entry["redirects"] or entry["error"]):
            add("sitemap_bad_url", url, f"Answered {entry['status'] or entry['error']}.")
        elif entry and url != start and url not in inlinks:
            add("orphan", url, "Listed in the sitemap, but no crawled page links to it.")

    for code, key, text in (
        ("http_not_redirected", "http_variant", "answers 200 without redirecting to HTTPS."),
        ("www_not_redirected", "www_variant", "also answers 200 instead of redirecting."),
    ):
        variant = site.get(key)
        if variant and variant["status"] == 200 and not variant["redirected"]:
            add(code, variant["url"], f"{variant['url']} {text}")
    return out
