"""A small website with deliberate SEO mistakes, for testing the crawler on your own machine.

Run: python testsite/server.py 8765
Then start OpenSEO with OPENSEO_ALLOW_PRIVATE_TARGETS=127.0.0.1:8765
"""
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def html(title="", description="", body="", head="", canonical=None, h1="Heading"):
    parts = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width, initial-scale=1">']
    if title:
        parts.append(f"<title>{title}</title>")
    if description:
        parts.append(f'<meta name="description" content="{description}">')
    if canonical:
        parts.append(f'<link rel="canonical" href="{canonical}">')
    parts.append(head)
    parts.append("</head><body>")
    if h1:
        parts.append(f"<h1>{h1}</h1>")
    parts.append(body)
    parts.append("</body></html>")
    return "".join(parts)


def words(seed: str) -> str:
    return "<p>" + " ".join(f"{seed}{i}" for i in range(130)) + "</p>"


DESC = "A sample description that is long enough to pass the length check for this test page."


def pages(external: str) -> dict:
    nav = '<a href="/">Home</a> <a href="/about">About</a>'
    return {
        "/": html("Sample Home Page for Testing", DESC, canonical="/", body=nav + words("home") + f"""
            <a href="/services">Services</a> <a href="/dup-one">One</a> <a href="/dup-two">Two</a>
            <a href="/missing">Missing page</a> <a href="/hop-1">Moved</a> <a href="/loop-a">Loop</a>
            <a href="/hidden">Hidden</a> <a href="/private/area">Private</a> <a href="/schema">Schema</a>
            <a href="/server-error">Error</a> <a href="/bare">Bare</a> <a href="/slow">Slow</a>
            <a href="{external}/ok">Partner</a> <a href="{external}/gone">Old partner</a>
            <a href="/about"></a> <img src="/a.png"> <img src="/b.png" alt="Logo">"""),
        "/about": html("About the Sample Company", DESC + " About.", canonical="/about", body=nav + words("about")),
        "/services": html("Our Services and Solutions", "", canonical="/services", h1="", body=nav + "<h3>Skipped</h3>"),
        "/dup-one": html("A Duplicated Page Title", DESC + " Dup.", body=nav + words("one")),
        "/dup-two": html("A Duplicated Page Title", DESC + " Dup.", body=nav + words("two")),
        "/hidden": html("A Page Hidden From Search", DESC + " Hidden.", head='<meta name="robots" content="noindex">',
                        body=nav + words("hidden")),
        "/private/area": html("Private Area", DESC, body=words("private")),
        "/schema": html("Structured Data Example", DESC + " Schema.", body=nav + words("schema"), head="""
            <script type="application/ld+json">{"@context":"https://schema.org","@type":"Organization","name":"Sample"}</script>
            <script type="application/ld+json">{ not json }</script>"""),
        "/bare": "<html><body><p>almost nothing</p></body></html>",
        "/slow": html("A Deliberately Slow Page", DESC + " Slow.", body=nav + words("slow")),
        "/lonely": html("A Page Only The Sitemap Knows", DESC + " Lonely.", body=nav + words("lonely")),
    }


def make_handler(external: str, slow_seconds: float = 0.2):
    site = pages(external)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def send(self, status, body="", ctype="text/html; charset=utf-8", headers=None):
            data = body.encode()
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)

        def do_GET(self):  # noqa: N802
            path = self.path.split("?")[0]
            base = f"http://{self.headers.get('Host')}"
            if path == "/robots.txt":
                self.send(200, f"User-agent: *\nDisallow: /private/\nSitemap: {base}/sitemap.xml\n", "text/plain")
            elif path == "/sitemap.xml":
                locs = "".join(f"<url><loc>{base}{p}</loc></url>" for p in ("/", "/about", "/services", "/lonely", "/missing"))
                self.send(200, f'<?xml version="1.0"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{locs}</urlset>',
                          "application/xml")
            elif path == "/hop-1":
                self.send(301, headers={"Location": "/hop-2"})
            elif path == "/hop-2":
                self.send(302, headers={"Location": "/about"})
            elif path == "/loop-a":
                self.send(302, headers={"Location": "/loop-b"})
            elif path == "/loop-b":
                self.send(302, headers={"Location": "/loop-a"})
            elif path == "/server-error":
                self.send(500, "boom")
            elif path == "/ok":
                self.send(200, "<p>ok</p>")
            elif path == "/to-private":
                self.send(302, headers={"Location": "http://169.254.169.254/latest/meta-data/"})
            elif path in site:
                if path == "/slow":
                    time.sleep(slow_seconds)
                self.send(200, site[path])
            else:
                self.send(404, html("Not found", "", "gone"))

        do_HEAD = do_GET

    return Handler


def serve(port: int, external: str) -> ThreadingHTTPServer:
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(external))


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
    print(f"Test website on http://127.0.0.1:{port}/")
    serve(port, "https://example.com").serve_forever()
