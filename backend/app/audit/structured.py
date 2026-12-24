"""Structured data detection (JSON-LD, Microdata, RDFa). Not Google Rich Results validation."""

import json

# Properties commonly recommended for a type. A guide, not an official validation rule set.
RECOMMENDED = {
    "Article": ["headline", "image", "datePublished", "author"],
    "BlogPosting": ["headline", "image", "datePublished", "author"],
    "NewsArticle": ["headline", "image", "datePublished", "author"],
    "Organization": ["name", "url", "logo"],
    "LocalBusiness": ["name", "address", "telephone"],
    "Product": ["name", "image", "offers"],
    "BreadcrumbList": ["itemListElement"],
    "FAQPage": ["mainEntity"],
    "WebSite": ["name", "url"],
    "Event": ["name", "startDate", "location"],
    "Recipe": ["name", "image"],
}


def _item(fmt: str, type_name: str, props: list[str]) -> dict:
    short = type_name.rstrip("/").split("/")[-1].split(":")[-1]
    return {
        "format": fmt,
        "type": short[:100],
        "properties": sorted(set(props))[:60],
        "missing": [p for p in RECOMMENDED.get(short, []) if p not in props],
    }


def _walk(node, items: list, depth: int = 0) -> None:
    if depth > 6 or len(items) >= 100:
        return
    if isinstance(node, list):
        for child in node:
            _walk(child, items, depth + 1)
    elif isinstance(node, dict):
        types = node.get("@type")
        for t in types if isinstance(types, list) else [types]:
            if isinstance(t, str):
                items.append(_item("JSON-LD", t, [k for k in node if not k.startswith("@")]))
        _walk(node.get("@graph"), items, depth + 1)


def extract_structured(soup) -> dict:
    items: list[dict] = []
    errors: list[str] = []
    for script in soup.find_all("script", type=lambda v: v and v.strip().lower() == "application/ld+json"):
        raw = script.string or script.get_text()
        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, RecursionError) as exc:
            errors.append(f"JSON-LD block could not be parsed: {str(exc)[:150]}")
            continue
        before = len(items)
        _walk(data, items)
        if len(items) == before:
            errors.append("JSON-LD block has no @type")
    for scope in soup.find_all(attrs={"itemscope": True})[:50]:
        props = [
            p["itemprop"] for p in scope.find_all(attrs={"itemprop": True}) if p.find_parent(attrs={"itemscope": True}) is scope
        ]
        props = [str(p if isinstance(p, str) else p[0]) for p in props]
        items.append(_item("Microdata", str(scope.get("itemtype") or "(no itemtype)"), props))
    for node in soup.find_all(attrs={"typeof": True})[:50]:
        props = [str(p.get("property")) for p in node.find_all(attrs={"property": True})]
        items.append(_item("RDFa", str(node.get("typeof")).split()[0] if node.get("typeof") else "(none)", props))
    return {"items": items[:100], "errors": errors[:20]}
