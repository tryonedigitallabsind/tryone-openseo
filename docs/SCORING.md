# How the health score is calculated

The score summarises the checks OpenSEO ran on one crawl. It is **not** a Google score and does not predict rankings or traffic.
The same crawl data always gives the same score.

1. For each check: `pass rate = 1 - affected URLs / URLs the check applies to`.
   Crawlability checks and the HTTPS check apply to every crawled URL; the rest apply to HTML pages.
2. Severity weights: critical 10, warning 4, recommendation 1, informational 0 (never changes the score).
3. A category score is the weighted mean of its pass rates, times 100.
4. Overall = weighted mean of categories: crawlability 25, metadata 20, content structure 15, link health 20, technical 20.
5. "On-page" combines metadata and content structure. "Technical SEO" combines crawlability, link health and technical.

If a crawl has no HTML pages, page-based categories are left out instead of being scored as perfect.
A single page's score in the page explorer is 100 minus 25 per critical, 10 per warning and 3 per recommendation.

Two audits are only fairly comparable when they used similar crawl settings.

## Checks

| Code | Title | Category | Severity |
|---|---|---|---|
| `http_4xx` | Client error (4xx) | crawlability | critical |
| `http_5xx` | Server error (5xx) | crawlability | critical |
| `fetch_failed` | URL could not be fetched | crawlability | critical |
| `redirect_loop` | Redirect loop | crawlability | critical |
| `redirect_chain` | Redirect chain | crawlability | warning |
| `noindex` | Page is set to noindex | crawlability | warning |
| `blocked_by_robots` | Blocked by robots.txt | crawlability | info |
| `robots_missing` | No robots.txt file | crawlability | recommendation |
| `robots_error` | robots.txt returns a server error | crawlability | critical |
| `sitemap_missing` | No XML sitemap found | crawlability | warning |
| `sitemap_invalid` | Sitemap is not valid | crawlability | warning |
| `sitemap_bad_url` | Sitemap lists a URL that is not a 200 page | crawlability | warning |
| `not_in_sitemap` | Indexable page missing from sitemap | crawlability | recommendation |
| `orphan` | Orphan page (in sitemap, no internal links found) | crawlability | warning |
| `deep_page` | Page is more than 4 clicks deep | crawlability | recommendation |
| `canonical_missing` | No canonical URL | crawlability | recommendation |
| `canonical_multiple` | Multiple canonical tags | crawlability | warning |
| `canonical_other` | Canonical points to another URL | crawlability | info |
| `canonical_broken` | Canonical target does not return 200 | crawlability | warning |
| `duplicate_content` | Same visible text on several URLs | crawlability | warning |
| `title_missing` | Missing title tag | metadata | critical |
| `title_multiple` | Multiple title tags | metadata | warning |
| `title_duplicate` | Duplicate title | metadata | warning |
| `title_length` | Title is very short or very long | metadata | recommendation |
| `description_missing` | Missing meta description | metadata | warning |
| `description_duplicate` | Duplicate meta description | metadata | warning |
| `description_length` | Meta description is very short or very long | metadata | recommendation |
| `viewport_missing` | No viewport meta tag | metadata | warning |
| `lang_missing` | No HTML language attribute | metadata | recommendation |
| `og_missing` | Incomplete Open Graph tags | metadata | recommendation |
| `twitter_missing` | No Twitter card tag | metadata | info |
| `h1_missing` | Missing H1 heading | content | warning |
| `h1_multiple` | Multiple H1 headings | content | recommendation |
| `heading_skip` | Heading levels are skipped | content | recommendation |
| `img_alt_missing` | Images without an alt attribute | content | warning |
| `thin_content` | Very little text (under 100 words) | content | info |
| `url_structure` | URL is long or hard to read | content | recommendation |
| `structured_missing` | No structured data | content | info |
| `jsonld_error` | Invalid structured data | content | warning |
| `schema_props` | Structured data missing recommended properties | content | recommendation |
| `broken_internal` | Broken internal link | links | critical |
| `broken_external` | Broken external link | links | warning |
| `link_redirect` | Internal link goes through a redirect | links | recommendation |
| `empty_anchor` | Link without text | links | recommendation |
| `nofollow_internal` | Internal nofollow link | links | info |
| `not_https` | Page served over HTTP | technical | critical |
| `http_not_redirected` | HTTP does not redirect to HTTPS | technical | warning |
| `www_not_redirected` | WWW and non-WWW both serve content | technical | warning |
| `mixed_content` | Mixed content on an HTTPS page | technical | warning |
| `header_hsts` | No Strict-Transport-Security header | technical | recommendation |
| `header_nosniff` | No X-Content-Type-Options header | technical | recommendation |
| `header_csp` | No Content-Security-Policy header | technical | info |
| `header_referrer` | No Referrer-Policy header | technical | info |
| `slow_response` | Slow server response (over 1.5 s) | technical | warning |
| `large_page` | Large HTML document (over 500 KB) | technical | recommendation |
| `charset_missing` | Content-Type has no character set | technical | info |
| `hreflang_invalid` | Invalid hreflang value | technical | warning |
| `hreflang_no_self` | hreflang set does not include the page itself | technical | recommendation |
| `hreflang_no_return` | hreflang target does not link back | technical | warning |
| `pagination` | Pagination links detected | technical | info |
