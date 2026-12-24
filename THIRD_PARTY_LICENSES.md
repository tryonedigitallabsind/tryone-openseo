# Third-party licences

Dependencies are installed from PyPI and npm and keep their own licences. Reviewed on 25 December 2026.

| Component | Licence | Note |
|---|---|---|
| FastAPI, SQLAlchemy, Alembic, Pydantic, BeautifulSoup4 | MIT | |
| Starlette, Uvicorn, httpx, httpcore, lxml, Protego | BSD-3-Clause | |
| ReportLab | BSD | |
| Pillow (used by ReportLab) | MIT-CMU | |
| certifi (used by httpx) | MPL-2.0 | used unmodified |
| psycopg | LGPL-3.0-only | used unmodified as a separate library, only for PostgreSQL |
| React, React Router, Recharts, Tailwind CSS | MIT | |
| lucide-react | ISC | |
| lightningcss (build tool) | MPL-2.0 | build time only |

These are compatible with releasing OpenSEO's own code under MIT. If you redistribute a built
Docker image, keep the licence files of the packages inside it. This is not legal advice.
