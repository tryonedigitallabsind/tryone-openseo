# Security policy

## Reporting

Email businessdevelopmentofficer@tryonedigitallabsind.com with steps to reproduce. Please do not open a public issue for a vulnerability. We aim to reply within 7 days.

## What protects the crawler

A crawler fetches addresses chosen by users, so server-side request forgery is the main risk.

- Only `http` and `https`, no credentials in URLs, only ports in `OPENSEO_ALLOWED_PORTS`.
- Localhost, private, loopback, link-local, shared, multicast and reserved addresses are refused, including IPv4 wrapped in IPv6.
- DNS is resolved by the app, every answer is checked, and the connection goes to the checked IP (protects against DNS rebinding).
- Each redirect target is validated again. Proxy environment variables are ignored.
- Timeouts, a response size cap (also after decompression), page, depth and job limits.
- Downloaded JavaScript and files are never executed. XML is parsed with entities and network access disabled.

The unit tests in `backend/tests/test_security.py` cover these.

## Deploying safely

- There are **no user accounts**. Anyone who can reach the app can use it. Keep it on localhost, or set
  `OPENSEO_API_TOKEN` and put it behind HTTPS with access control.
- Never set `OPENSEO_ALLOW_PRIVATE_TARGETS` on a shared or public server.
- As a second layer, block the server's outbound access to private networks and cloud metadata with a firewall.

## Known limits

- The rate limit is in memory, per client address. Behind a reverse proxy all users share one address.
- External link checks request one URL per link and do not read the other site's robots.txt.
- CSV cells that look like formulas are prefixed to stop spreadsheet injection; still treat exports of unknown sites with care.
- Pillow (used by ReportLab) had an open advisory, CVE-2026-137940, with no fixed release on 25 December 2026. OpenSEO only passes it its own logo file.
