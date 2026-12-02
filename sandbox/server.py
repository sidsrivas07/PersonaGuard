"""Run with `python -m sandbox.server`; binds to localhost:9000 only."""

import json
import time
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from sandbox.fixtures import BREACHES, PAGES, PERSONAS, gallery_images


class Handler(BaseHTTPRequestHandler):
    def send(self, status, body, content_type="text/html; charset=utf-8"):
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        email = query.get("email", [""])[0].lower()
        if parsed.path == "/":
            links = "".join(
                f"<li><a href='/{escape(p['kind'])}/{escape(p['id'])}'>{escape(p['title'])}</a> "
                f"<small>({escape(p['kind'])}, {escape(p['email'])})</small></li>"
                for p in PAGES
            )
            self.send(
                200,
                "<!doctype html><html><title>PersonaGuard Sandbox Fake Web</title><body>"
                "<h1>PersonaGuard Sandbox Fake Web (localhost:9000)</h1>"
                "<p>Invented local pages and endpoints for testing PersonaGuard in <strong>Sandbox web</strong> mode.</p>"
                "<h2>Endpoints</h2><ul>"
                "<li><a href='/api/personas'>/api/personas</a></li>"
                "<li><a href='/api/breach?email=member1@example.invalid'>/api/breach?email=member1@example.invalid</a></li>"
                "<li><a href='/gallery'>/gallery</a> (local face fixtures)</li>"
                "</ul>"
                f"<h2>Mock Pages</h2><ul>{links}</ul>"
                "</body></html>",
            )
            return
        if parsed.path == "/api/index":
            source = query.get("source", [""])[0]
            pages = [{**p, "url": f"http://localhost:9000/{p['kind']}/{p['id']}"}
                     for p in PAGES if p["email"] == email and
                     (p["source"] == source or (p["id"] == "m1-phone" and source == "forum"))]
            self.send(200, json.dumps(pages), "application/json")
            return
        if parsed.path == "/api/personas":
            self.send(200, json.dumps(PERSONAS), "application/json")
            return
        if parsed.path == "/api/breach":
            self.send(200, json.dumps(BREACHES.get(email, {})), "application/json")
            return
        if parsed.path == "/api/fail/timeout":
            time.sleep(4)
            self.send(200, "late")
            return
        if parsed.path == "/api/fail/http500":
            self.send(500, "Simulated source failure")
            return
        if parsed.path == "/api/fail/quota":
            self.send(429, "quota reached")
            return
        if parsed.path == "/api/fail/malformed":
            self.send(200, "{broken JSON", "application/json")
            return
        if parsed.path == "/gallery":
            items = [f"<li><a href='/gallery/item/{escape(item['file'])}'>"
                     f"<img width='160' src='/gallery/{escape(item['file'])}' alt='{escape(item['subject'])} photo'>"
                     f"<strong>{escape(item['subject'])}</strong> · {escape(item['role'])}</a></li>"
                     for item in gallery_images()]
            self.send(200, "<h1>Local user-provided face fixtures</h1>"
                           "<p>Portraits are local match candidates; group scenes are context only.</p><ul>"
                           + "".join(items) + "</ul>")
            return
        if parsed.path.startswith("/gallery/item/"):
            name = parsed.path.removeprefix("/gallery/item/")
            item = next((entry for entry in gallery_images() if entry["file"] == name), None)
            if item is None:
                self.send(404, "Image page not found")
                return
            self.send(200, f"<!doctype html><html><title>{escape(item['subject'])} fixture</title><body>"
                      f"<h1>{escape(item['subject'])}</h1><p>{escape(item['caption'])}</p>"
                      f"<img src='/gallery/{escape(name)}' alt='{escape(item['subject'])} local fixture'>"
                      "<p>PersonaGuard Sandbox: supplied locally for face comparison; results need confirmation.</p>"
                      "<p><a href='/gallery'>Back to gallery</a></p></body></html>")
            return
        if parsed.path.startswith("/gallery/"):
            gallery = (Path(__file__).parent / "gallery").resolve()
            relative = parsed.path.removeprefix("/gallery/")
            image = (gallery / relative).resolve()
            allowed = any(item["file"] == relative for item in gallery_images())
            if not allowed or image.suffix.lower() not in (".jpg", ".jpeg", ".png") or not image.is_file():
                self.send(404, "Image not found")
                return
            self.send(200, image.read_bytes(), "image/png" if image.suffix.lower() == ".png" else "image/jpeg")
            return
        page = next((p for p in PAGES if parsed.path == f"/{p['kind']}/{p['id']}"), None)
        if page:
            title, body = escape(page["title"]), escape(page["body"])
            if page["kind"] == "social":
                html = f"<main><header><h1>{title}</h1></header><section class='bio'>{body}</section></main>"
            elif page["kind"] == "directory":
                html = f"<table><tr><th>Listing</th><td>{title}</td></tr><tr><th>Details</th><td>{body}</td></tr></table>"
            elif page["kind"] == "news":
                html = f"<article><h1>{title}</h1><p>{body}</p></article>"
            else:
                html = f"<pre>FORUM POST\n{title}\n{body}</pre>"
            self.send(200, f"<!doctype html><html><title>{title}</title><body>{html}</body></html>")
            return
        self.send(404, "Not found")


if __name__ == "__main__":
    print("Sandbox fake web: http://localhost:9000")
    ThreadingHTTPServer(("127.0.0.1", 9000), Handler).serve_forever()
