# TRYONE OpenSEO

Open-source website SEO auditing and crawling toolkit.
A **TRYONE OPEN SOURCE INITIATIVE** project by [Tryone Digital Labs](https://www.tryonedigitallabsind.com/). *Build. Share. Empower.*

Self-hosted. No paid APIs, no API keys, no analytics. Crawl results stay in your own database.

![Audit overview](docs/screenshots/overview.png)

## Features

- **Projects** with saved crawl settings, history and audit comparison
- **Crawler**: internal links and sitemaps, robots.txt respected by default, redirect chains and loops, broken links, depth, page, delay and concurrency limits, include/exclude rules, live progress, cancel
- **Audits**: titles, descriptions, headings, canonicals, meta robots, images, links, security headers, mixed content, Open Graph, Twitter cards, hreflang, JSON-LD, Microdata and RDFa
- **Issues** with explanation and fix, filters, notes and resolved status
- **Explorers** for pages and sitemaps
- **Health score** with a [published formula](docs/SCORING.md). It is not a Google score.
- **Reports** in PDF, CSV and JSON
- Dark and light themes, works on phones

| Dashboard | Technical SEO | Light theme |
|---|---|---|
| ![](docs/screenshots/dashboard.png) | ![](docs/screenshots/technical.png) | ![](docs/screenshots/dashboard-light.png) |

Screenshots show audits of the bundled test website, which contains deliberate mistakes.

## Run with Docker

```bash
git clone https://github.com/tryonedigitallabsind/tryone-openseo.git
cd tryone-openseo
docker compose up --build
```

Open http://localhost:8000. Data is kept in a Docker volume (SQLite).

For PostgreSQL, set `POSTGRES_PASSWORD` and `OPENSEO_DATABASE_URL=postgresql://openseo:<password>@db:5432/openseo` in `.env`, then:

```bash
docker compose --profile postgres up --build
```

## Run without Docker

Needs Python 3.11+ (tested on 3.13) and Node.js 22.

```bash
cd frontend && npm ci && npm run build && cd ..
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

Database migrations run automatically at start. Open http://localhost:8000.

**Development:** run `uvicorn app.main:app --reload` in `backend/` and `npm run dev` in `frontend/`, then open the address Vite prints. `/api` is proxied to port 8000.

## Environment variables

See [.env.example](.env.example).

| Variable | Default | Meaning |
|---|---|---|
| `OPENSEO_DATABASE_URL` | `sqlite:///./openseo.db` | SQLite or PostgreSQL |
| `OPENSEO_API_TOKEN` | empty | Require this bearer token on the API (enter it under Settings in the app) |
| `OPENSEO_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Accepted Host headers |
| `OPENSEO_CORS_ORIGINS` | empty | Extra origins allowed to call the API |
| `OPENSEO_ALLOWED_PORTS` | `80,443` | Ports the crawler may connect to |
| `OPENSEO_MAX_PAGES_LIMIT` / `_DEPTH_LIMIT` / `_CONCURRENCY_LIMIT` | 2000 / 20 / 8 | Upper bounds for crawl settings |
| `OPENSEO_MAX_CONCURRENT_JOBS` | 2 | Crawls running at once |
| `OPENSEO_MAX_RESPONSE_BYTES` | 3145728 | Largest page read |
| `OPENSEO_MIN_DELAY_MS` | 200 | Smallest delay between requests |
| `OPENSEO_RATE_LIMIT_PER_MINUTE` | 20 | Limit on actions that start outgoing requests |
| `OPENSEO_ALLOW_PRIVATE_TARGETS` | empty | **Dangerous**, local testing only |

## Deploy on a Linux VPS

1. Install Docker Engine with the Compose plugin, and copy the project to the server.
2. Create `.env` with `OPENSEO_API_TOKEN` (for example `openssl rand -hex 32`) and `OPENSEO_ALLOWED_HOSTS=seo.example.com,localhost,127.0.0.1`.
3. `docker compose up -d --build`. The app listens on `127.0.0.1:8000` only.
4. Put a reverse proxy with HTTPS in front. With Caddy the whole configuration is:

   ```
   seo.example.com {
       reverse_proxy 127.0.0.1:8000
   }
   ```

5. Read [SECURITY.md](SECURITY.md). There are no user accounts, so restrict who can reach the site.
6. Back up the database volume.

## API

Interactive documentation is at `/api/docs` (its page assets load from a public CDN) and the OpenAPI schema at `/api/openapi.json`.

```bash
curl -X POST localhost:8000/api/projects -H 'Content-Type: application/json' \
  -d '{"name":"My site","url":"https://example.com/"}'
curl -X POST localhost:8000/api/projects/1/crawl -H 'Content-Type: application/json' -d '{}'
curl localhost:8000/api/crawls/1
curl -o report.pdf 'localhost:8000/api/crawls/1/report?format=pdf'
```

## Testing

```bash
cd backend && pip install -r requirements-dev.txt
ruff check . && mypy app && pytest
# Same tests on PostgreSQL:
TEST_DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/openseo_test pytest

cd ../frontend && npm run typecheck && npm test && npm run build
```

Browser tests (from the project root):

```bash
python testsite/server.py 8765
# second terminal, in backend/
OPENSEO_ALLOW_PRIVATE_TARGETS=127.0.0.1:8765 OPENSEO_RATE_LIMIT_PER_MINUTE=200 uvicorn app.main:app --port 8000
# third terminal, in frontend/
npx playwright install chromium && npm run e2e
```

## Limitations

- JavaScript is not executed. Content rendered only in the browser is not seen.
- Run exactly one server process. Crawl jobs live in it, and interrupted crawls are marked as such after a restart.
- No user accounts or roles.
- Database writes are synchronous inside the crawler, so very large crawls can slow the interface.
- PDF reports may not render complex scripts (for example Indic or Arabic) correctly.
- Structured data checks are not Google's validator.
- External links are checked up to a limit of 200 per crawl.
- More in [SECURITY.md](SECURITY.md).

## Contributing and support

[CONTRIBUTING.md](CONTRIBUTING.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [SUPPORT.md](SUPPORT.md) · [CHANGELOG.md](CHANGELOG.md)

Only crawl websites you own or have permission to audit.

## Licence

[MIT](LICENSE). Dependencies keep their own licences: [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md). The Tryone name and logo are not covered.
