"""URL normalisation and site scoping."""

import posixpath
import re
from urllib.parse import quote, urljoin, urlsplit, urlunsplit


def normalize(url: str, base: str | None = None) -> str | None:
    """Canonical string form of an http(s) URL, or None if it is not crawlable."""
    url = url.strip()
    if base:
        url = urljoin(base, url)
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError:
        return None
    scheme = p.scheme.lower()
    if scheme not in ("http", "https") or not p.hostname or p.username is not None:
        return None
    host = p.hostname.lower().rstrip(".")
    try:
        host = host.encode("idna").decode() if not host.isascii() else host
    except UnicodeError:
        return None
    netloc = f"[{host}]" if ":" in host else host
    if port and port != {"http": 80, "https": 443}[scheme]:
        netloc += f":{port}"
    path = p.path or "/"
    if "/." in path:
        trailing = path.endswith(("/", "/.", "/.."))
        path = posixpath.normpath(path)
        if trailing and not path.endswith("/"):
            path += "/"
    path = re.sub(r"%[0-9a-fA-F]{2}", lambda m: m.group().upper(), quote(path, safe="/%:@!$&'()*+,;=-._~"))
    query = quote(p.query, safe="=&%:@!$'()*+,;/?-._~")
    result = urlunsplit((scheme, netloc, path, query, ""))
    return result if len(result) <= 2048 else None


def site_key(url: str) -> str:
    p = urlsplit(url)
    host = (p.hostname or "").removeprefix("www.")
    return f"{host}:{p.port}" if p.port else host


def same_site(a: str, b: str) -> bool:
    return site_key(a) == site_key(b)


def origin(url: str) -> str:
    p = urlsplit(url)
    return f"{p.scheme}://{p.netloc}"
