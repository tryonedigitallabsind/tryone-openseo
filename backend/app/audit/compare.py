"""Compares two audit runs of a project using stored data only."""


def compare(base: dict, target: dict) -> dict:
    """Each side: {"issues": {fingerprint: issue}, "pages": {url: status}, "scores": dict}."""
    old, new = base["issues"], target["issues"]
    gone = [old[k] for k in old.keys() - new.keys()]
    # An issue only counts as resolved if its URL was looked at again.
    seen = set(target["pages"])
    site_level = {
        "robots_missing",
        "robots_error",
        "sitemap_missing",
        "sitemap_invalid",
        "http_not_redirected",
        "www_not_redirected",
    }
    resolved = [i for i in gone if i["url"] in seen or i["code"] in site_level]
    not_rechecked = [i for i in gone if i not in resolved]
    status_changes = [
        {"url": u, "before": base["pages"][u], "after": target["pages"][u]}
        for u in sorted(base["pages"].keys() & target["pages"].keys())
        if base["pages"][u] != target["pages"][u]
    ]
    scores = {}
    for key, value in target["scores"].items():
        before = base["scores"].get(key)
        if key != "checks" and value is not None and before is not None:
            scores[key] = {"before": before, "after": value, "change": round(value - before, 1)}

    def ordered(items):
        rank = {"critical": 0, "warning": 1, "recommendation": 2, "info": 3}
        return sorted(items, key=lambda i: (rank[i["severity"]], i["code"], i["url"]))

    return {
        "new": ordered(new[k] for k in new.keys() - old.keys()),
        "resolved": ordered(resolved),
        "persistent": ordered(new[k] for k in new.keys() & old.keys()),
        "not_rechecked": ordered(not_rechecked),
        "urls": {
            "before": len(base["pages"]),
            "after": len(target["pages"]),
            "added": sorted(target["pages"].keys() - base["pages"].keys()),
            "removed": sorted(base["pages"].keys() - target["pages"].keys()),
        },
        "status_changes": status_changes,
        "scores": scores,
    }
