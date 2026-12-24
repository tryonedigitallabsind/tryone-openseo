import gzip

import pytest

from app.audit.extract import extract
from app.crawler.sitemap import parse_robots, parse_sitemap
from app.crawler.urls import normalize, same_site

PAGE = b"""<!doctype html><html lang="en-IN"><head>
<title> First  title </title><title>Second</title>
<meta name="Description" content="About  us">
<meta name="robots" content="index, follow">
<link rel="canonical" href="/page">
<link rel="alternate" hreflang="hi" href="/hi/page">
<link rel="next" href="?p=2">
<meta property="og:title" content="OG">
<script type="application/ld+json">{"@graph":[{"@type":"Product","name":"X"}]}</script>
<script>window.never = "counted words here"</script>
</head><body>
<h1>Main</h1><h3>Jumped</h3>
<p>one two three</p>
<a href="/a#frag">A</a><a href="https://other.example/">Out</a><a href="mailto:x@y.z">m</a><a href="/b"></a>
<a href="/c" rel="nofollow">C</a>
<img src="x.png"><img src="y.png" alt="">
<img src="http://insecure.example/z.png" alt="z">
<div itemscope itemtype="https://schema.org/Organization"><span itemprop="name">N</span></div>
<div vocab="https://schema.org/" typeof="Event"><span property="name">E</span></div>
</body></html>"""


def test_metadata_extraction():
    d = extract(PAGE, "https://www.example.com/page")
    assert d["title"] == "First title" and len(d["titles"]) == 2
    assert d["description"] == "About us"
    assert d["h1"] == ["Main"] and [level for level, _ in d["headings"]] == [1, 3]
    assert d["canonical"] == "https://www.example.com/page"
    assert d["lang"] == "en-IN"
    assert d["hreflang"] == [{"lang": "hi", "url": "https://www.example.com/hi/page"}]
    assert d["pagination"] == {"next": "https://www.example.com/page?p=2"}
    assert d["og"]["title"] == "OG"
    assert d["mixed"] == ["http://insecure.example/z.png"]
    assert "counted" not in str(d["word_count"]) and d["word_count"] < 20


def test_links_and_images():
    d = extract(PAGE, "https://www.example.com/page")
    links = {link["url"]: link for link in d["links"]}
    assert set(links) == {
        "https://www.example.com/a",
        "https://other.example/",
        "https://www.example.com/b",
        "https://www.example.com/c",
    }
    assert links["https://other.example/"]["internal"] is False
    assert links["https://www.example.com/b"]["anchor"] == ""
    assert links["https://www.example.com/c"]["nofollow"] is True
    assert [i["alt"] for i in d["images"]] == [None, "", "z"]


def test_structured_data():
    items = {i["format"]: i for i in extract(PAGE, "https://example.com/")["structured"]["items"]}
    assert items["JSON-LD"]["type"] == "Product" and "offers" in items["JSON-LD"]["missing"]
    assert items["Microdata"]["type"] == "Organization"
    assert items["RDFa"]["type"] == "Event"
    broken = extract(b'<script type="application/ld+json">{oops</script>', "https://example.com/")
    assert broken["structured"]["errors"]


def test_non_utf8_charset():
    html = "<title>Café déjà</title>".encode("latin-1")
    assert extract(html, "https://example.com/", "latin-1")["title"] == "Café déjà"


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("HTTP://Example.COM:80", "http://example.com/"),
        ("https://example.com:443/a/./b/../c?x=1#y", "https://example.com/a/c?x=1"),
        ("https://example.com/a b", "https://example.com/a%20b"),
        ("https://example.com/%c3%a9", "https://example.com/%C3%A9"),
        ("https://bücher.example/", "https://xn--bcher-kva.example/"),
        ("mailto:a@b.c", None),
        ("https://user@example.com/", None),
        ("https://example.com:abc/", None),
    ],
)
def test_normalize(raw, expected):
    assert normalize(raw) == expected


def test_relative_and_same_site():
    assert normalize("../x", "https://example.com/a/b") == "https://example.com/x"
    assert same_site("https://www.example.com/", "http://example.com/a")
    assert not same_site("https://blog.example.com/", "https://example.com/")


def test_robots_rules():
    robots = parse_robots(
        "https://e.com/robots.txt",
        "User-agent: *\nDisallow: /private/\nAllow: /private/ok\nCrawl-delay: 2\nSitemap: https://e.com/s.xml\n",
    )
    assert not robots.allowed("https://e.com/private/x", "TryoneOpenSEO")
    assert robots.allowed("https://e.com/private/ok", "TryoneOpenSEO")
    assert robots.delay("TryoneOpenSEO") == 2
    assert robots.sitemaps == ["https://e.com/s.xml"]
    robots.status = 503
    assert not robots.allowed("https://e.com/", "TryoneOpenSEO")


NS = 'xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"'


def test_sitemap_and_index():
    urlset = f"<urlset {NS}><url><loc>https://e.com/a</loc><lastmod>2026-01-01</lastmod></url></urlset>".encode()
    assert parse_sitemap(urlset, "https://e.com/sitemap.xml") == ("urlset", [("https://e.com/a", "2026-01-01")])
    index = f"<sitemapindex {NS}><sitemap><loc>https://e.com/s1.xml</loc></sitemap></sitemapindex>".encode()
    assert parse_sitemap(index, "https://e.com/")[0] == "index"
    assert parse_sitemap(gzip.compress(urlset), "https://e.com/")[1][0][0] == "https://e.com/a"


@pytest.mark.parametrize("data", [b"<html></html>", b"not xml", b"", b"<urlset><url>"])
def test_invalid_sitemap(data):
    with pytest.raises(ValueError):
        parse_sitemap(data, "https://e.com/")


def test_sitemap_does_not_read_local_files():
    evil = (
        b'<?xml version="1.0"?><!DOCTYPE urlset [<!ENTITY x SYSTEM "file:///etc/hostname">]>'
        b"<urlset><url><loc>https://e.com/&x;</loc></url></urlset>"
    )
    _kind, entries = parse_sitemap(evil, "https://e.com/")
    with open("/etc/hostname") if __import__("os").path.exists("/etc/hostname") else __import__("io").StringIO("zz") as f:
        secret = f.read().strip() or "zz"
    assert all(secret not in url for url, _ in entries)
