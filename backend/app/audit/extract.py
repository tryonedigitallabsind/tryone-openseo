"""Turns an HTML document into the facts the checks need. Nothing is executed."""

import hashlib
import re

from bs4 import BeautifulSoup

from app.audit.structured import extract_structured
from app.crawler.urls import normalize, same_site

MAX_LINKS = 1500


def _text(node) -> str:
    return " ".join(node.get_text(" ", strip=True).split()) if node else ""


def _rels(tag) -> list[str]:
    rel = tag.get("rel") or []
    return [r.lower() for r in (rel if isinstance(rel, list) else rel.split())]


def _attr(tag, name: str) -> str:
    """An attribute as plain text (BeautifulSoup returns a list for some of them)."""
    value = tag.get(name)
    if value is None:
        return ""
    return value if isinstance(value, str) else " ".join(value)


def _decode(html: bytes, charset: str | None) -> str | bytes:
    """Use the declared charset, else UTF-8; otherwise leave the bytes for the parser to sniff."""
    for name, errors in ((charset, "replace"), ("utf-8", "strict")):
        if name:
            try:
                return html.decode(name, errors)
            except (LookupError, UnicodeDecodeError):
                continue
    return html


def extract(html: bytes, url: str, charset: str | None = None) -> dict:
    soup = BeautifulSoup(_decode(html, charset), "lxml")
    base_tag = soup.find("base", href=True)
    base = (normalize(_attr(base_tag, "href"), url) if base_tag else None) or url

    def metas(attr: str, name: str) -> list[str]:
        return [" ".join(_attr(m, "content").split()) for m in soup.find_all("meta") if (_attr(m, attr)).strip().lower() == name]

    titles = [_text(t) for t in soup.find_all("title") if not t.find_parent("svg")]
    canonicals = [
        normalize(_attr(t, "href"), base) or _attr(t, "href").strip()[:2048]
        for t in soup.find_all("link", href=True)
        if "canonical" in _rels(t)
    ]
    robots = ",".join(metas("name", "robots") + metas("name", "googlebot")).lower()
    page_nofollow = "nofollow" in robots or "none" in [p.strip() for p in robots.split(",")]

    links = []
    for a in soup.find_all(["a", "area"], href=True)[:MAX_LINKS]:
        href = _attr(a, "href").strip()
        if not href or href.startswith("#"):
            continue
        target = normalize(href, base)
        if not target:
            continue
        img = a.find("img", alt=True)
        anchor = _text(a) or (_attr(a, "aria-label") or _attr(a, "title")).strip() or (_attr(img, "alt").strip() if img else "")
        links.append(
            {
                "url": target,
                "anchor": anchor[:300],
                "internal": same_site(target, url),
                "nofollow": page_nofollow or "nofollow" in _rels(a),
            }
        )

    images = [{"src": (i.get("src") or i.get("data-src") or "")[:500], "alt": i.get("alt")} for i in soup.find_all("img")]
    headings = [(int(h.name[1]), _text(h)[:300]) for h in soup.find_all(re.compile(r"^h[1-6]$"))]

    mixed = []
    if url.startswith("https://"):
        for name, attr in (
            ("img", "src"),
            ("script", "src"),
            ("iframe", "src"),
            ("source", "src"),
            ("video", "src"),
            ("audio", "src"),
            ("link", "href"),
            ("object", "data"),
            ("form", "action"),
        ):
            for tag in soup.find_all(name):
                value = (_attr(tag, attr)).strip()
                if name == "link" and not set(_rels(tag)) & {"stylesheet", "icon", "preload", "modulepreload"}:
                    continue
                if value.lower().startswith("http://"):
                    mixed.append(value[:500])

    hreflang = [
        {"lang": _attr(t, "hreflang").strip(), "url": normalize(_attr(t, "href"), base) or ""}
        for t in soup.find_all("link", href=True, hreflang=True)
        if "alternate" in _rels(t)
    ]
    pagination = {
        rel: normalize(_attr(t, "href"), base)
        for t in soup.find_all(["link", "a"], href=True)
        for rel in _rels(t)
        if rel in ("next", "prev")
    }
    structured = extract_structured(soup)

    for tag in soup(["script", "style", "noscript", "template", "svg"]):
        tag.decompose()
    text = _text(soup.body or soup)
    words = re.findall(r"[^\W_]+(?:['’\-][^\W_]+)*", text)
    html_tag = soup.find("html")

    return {
        "titles": titles,
        "title": titles[0] if titles else "",
        "descriptions": metas("name", "description"),
        "description": (metas("name", "description") or [""])[0],
        "headings": headings[:200],
        "h1": [t for level, t in headings if level == 1],
        "canonicals": canonicals,
        "canonical": canonicals[0] if canonicals else "",
        "robots": robots,
        "lang": _attr(html_tag, "lang").strip() if html_tag else "",
        "viewport": bool(metas("name", "viewport")),
        "og": {k: (metas("property", f"og:{k}") or [""])[0] for k in ("title", "description", "image", "url", "type")},
        "twitter": {k: (metas("name", f"twitter:{k}") or [""])[0] for k in ("card", "title", "image")},
        "links": links,
        "images": images[:500],
        "image_count": len(images),
        "mixed": mixed[:50],
        "hreflang": hreflang[:100],
        "pagination": pagination,
        "structured": structured,
        "word_count": len(words),
        "content_hash": hashlib.sha256(" ".join(words).lower().encode()).hexdigest() if words else "",
    }
