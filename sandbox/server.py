"""Run with `python -m sandbox.server`; binds to localhost:9000 only."""

import json
import re
import time
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from sandbox.fixtures import BREACHES, FAILURE_SOURCES, PAGES, PERSONAS, gallery_images


SITE_LINKS = (("/", "Home"), ("/social/m1-name", "Social"),
              ("/directory/m1-phone", "Directory"), ("/news/m1-email", "News"),
              ("/forum/m1-id", "Forum"), ("/breach", "Breach API"), ("/gallery", "Gallery"))
PERSONA_CASES = {
    "member1@example.invalid": "All severities, name collision, duplicate URL",
    "member2@example.invalid": "Name-only review and obfuscated email",
    "member3@example.invalid": "Article and fake breach record",
    "zero@example.invalid": "No exposure, empty scan",
    "collision@example.invalid": "Same name, different city and account",
}


def highlight_json(value):
    """Mark up JSON tokens for the local docs viewer; the API still serves raw JSON."""
    lines = []
    for line in json.dumps(value, indent=2).splitlines():
        escaped = escape(line)
        match = re.match(r'(\s*)(&quot;.*?&quot;)(: )(.*?)(,?)$', escaped)
        if match:
            space, key, colon, raw_value, comma = match.groups()
            value_class = "json-string" if raw_value.startswith("&quot;") else "json-number"
            escaped = (f"{space}<span class='json-key'>{key}</span>{colon}"
                       f"<span class='{value_class}'>{raw_value}</span>{comma}")
        lines.append(escaped)
    return "\n".join(lines)


def page_shell(title, site, body):
    nav = "".join(f"<a href='{url}'>{escape(label)}</a>" for url, label in SITE_LINKS)
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{escape(title)} · PersonaGuard Sandbox</title>"
            "<link rel='stylesheet' href='/style.css'></head>"
            f"<body class='site-{escape(site)}'><div class='sandbox-banner'>"
            "PersonaGuard Sandbox: fake data for testing only"
            "<span> · Local photo fixtures are user provided</span></div>"
            f"<header class='site-header'><a class='brand' href='/'>PG<span>Sandbox</span></a>"
            f"<nav aria-label='Sandbox sites'>{nav}</nav></header>"
            f"<main id='main' class='container'>{body}</main>"
            "<footer class='site-footer'>Local sandbox · No external resources · "
            "<a href='/'>Back to home</a></footer></body></html>")


def landing_page():
    sites = (("social", "Social profiles", "Blue profile cards with bios and linked accounts", "/social/m1-name"),
             ("directory", "People directory", "Teal listing rows and location context", "/directory/m1-phone"),
             ("news", "News & blog", "Warm article pages with obfuscated contact text", "/news/m1-email"),
             ("forum", "Forum & paste", "Dark monospace posts with planted identifiers", "/forum/m1-id"),
             ("breach", "Breach API docs", "Local JSON viewer and lookup examples", "/breach"),
             ("gallery", "Photo gallery", "User-provided portraits and group scenes", "/gallery"))
    cards = "".join(f"<a class='site-card {key}' href='{url}'><span class='eyebrow'>{escape(key)}</span>"
                    f"<strong>{escape(name)}</strong><span>{escape(description)}</span><b aria-hidden='true'>↗</b></a>"
                    for key, name, description, url in sites)
    personas = "".join(f"<li><strong>{escape(details['name'])}</strong><span>{escape(email)} · "
                       f"{escape(details['city'])}<br>{escape(PERSONA_CASES[email])}</span></li>"
                       for email, details in PERSONAS.items())
    failures = "".join(f"<li><a href='/api/fail/{name}'><code>/api/fail/{name}</code></a>"
                       f"<span>{escape({'timeout':'responds too late','http500':'returns HTTP 500','quota':'returns HTTP 429','malformed':'returns invalid JSON'}[name])}</span></li>"
                       for name in FAILURE_SOURCES)
    body = ("<section class='hero'><span class='eyebrow'>Local testing environment</span>"
            "<h1>A small, entirely local internet.</h1><p>Explore distinct fake sites, planted exposures, "
            "and source failures. The photos in the gallery were supplied by the user and stay on this machine.</p>"
            "<a class='button' href='/gallery'>Explore gallery <span aria-hidden='true'>→</span></a></section>"
            f"<section><div class='section-head'><h2>Mock sites</h2><p>Choose a site to inspect its evidence.</p></div><div class='site-grid'>{cards}</div></section>"
            f"<section class='two-column'><div class='panel'><h2>Fake personas</h2><ul class='persona-list'>{personas}</ul></div>"
            f"<div class='panel'><h2>Failure modes</h2><ul class='failure-list'>{failures}</ul>"
            "<p class='muted'>These endpoints are deliberately unhealthy so scans can show honest source states.</p></div></section>")
    return page_shell("Home", "home", body)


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
            self.send(200, landing_page())
            return
        if parsed.path == "/style.css":
            self.send(200, (Path(__file__).parent / "style.css").read_bytes(), "text/css; charset=utf-8")
            return
        if parsed.path == "/breach":
            sample = highlight_json(BREACHES.get("member1@example.invalid", {}))
            body = ("<section class='article-head'><span class='eyebrow'>Local API reference</span>"
                    "<h1>Breach lookup</h1><p>This simulated endpoint returns invented records only. "
                    "No email is sent to an outside service.</p></section>"
                    "<div class='code-panel'><div class='code-toolbar'><span>GET request</span>"
                    "<span class='status-pill'>200 · JSON</span></div>"
                    "<pre><code>GET /api/breach?email=member1@example.invalid</code></pre></div>"
                    "<div class='code-panel'><div class='code-toolbar'><span>Example response</span>"
                    "<a href='/api/breach?email=member1@example.invalid'>Open raw JSON ↗</a></div>"
                    f"<pre><code class='json'>{sample}</code></pre></div>"
                    "<p class='muted'>Try <a href='/api/personas'>/api/personas</a> for all invented personas.</p>")
            self.send(200, page_shell("Breach API", "breach", body))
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
            self.send(200, "late", "text/plain; charset=utf-8")
            return
        if parsed.path == "/api/fail/http500":
            self.send(500, "Simulated source failure", "text/plain; charset=utf-8")
            return
        if parsed.path == "/api/fail/quota":
            self.send(429, "quota reached", "text/plain; charset=utf-8")
            return
        if parsed.path == "/api/fail/malformed":
            self.send(200, "{broken JSON", "application/json")
            return
        if parsed.path == "/gallery":
            items = [f"<a class='photo-card' href='/gallery/item/{escape(item['file'])}'>"
                     f"<img loading='lazy' src='/gallery/{escape(item['file'])}' alt='{escape(item['subject'])} · {escape(item['role'])}'>"
                     f"<span class='photo-caption'><strong>{escape(item['subject'])}</strong>"
                     f"<small>{escape(item['role'])} · {item['face_count']} detected face(s)</small></span></a>"
                     for item in gallery_images()]
            body = ("<section class='article-head'><span class='eyebrow'>Local photo fixtures</span>"
                    "<h1>Gallery</h1><p>Portraits and group scenes are local match candidates. "
                    "For group scenes, the scan compares every detected face. Every result still needs manual confirmation.</p>"
                    "</section><div class='photo-grid'>" + "".join(items) + "</div>")
            self.send(200, page_shell("Gallery", "gallery", body))
            return
        if parsed.path.startswith("/gallery/item/"):
            name = parsed.path.removeprefix("/gallery/item/")
            item = next((entry for entry in gallery_images() if entry["file"] == name), None)
            if item is None:
                self.send(404, "Image page not found")
                return
            body = (f"<a class='back-link' href='/gallery'>← Back to gallery</a>"
                    f"<section class='photo-detail'><img src='/gallery/{escape(name)}' alt='{escape(item['subject'])} local fixture'>"
                    f"<div><span class='eyebrow'>{escape(item['role'])} · local fixture</span>"
                    f"<h1>{escape(item['subject'])}</h1><p>{escape(item['caption'])}</p>"
                    f"<dl><dt>Source folder</dt><dd>{escape(item['source_folder'])}</dd>"
                    f"<dt>Resolution</dt><dd>{item['resolution'][0]} × {item['resolution'][1]}</dd>"
                    f"<dt>Detected faces</dt><dd>{item['face_count']}</dd></dl>"
                    "<p class='muted'>Supplied locally for testing; results need manual confirmation.</p></div></section>")
            self.send(200, page_shell(f"{item['subject']} fixture", "gallery", body))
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
                initials = "".join(part[0] for part in page["title"].split()[:2])
                html = (f"<div class='profile-cover'></div><article class='profile-card'>"
                        f"<div class='avatar' aria-label='Text avatar'>{escape(initials)}</div>"
                        f"<span class='eyebrow'>Public profile · simulated</span><h1>{title}</h1>"
                        f"<p class='bio'>{body}</p><div class='profile-meta'><span>Public bio</span>"
                        "<span>Last updated this week</span></div><h2>Linked accounts</h2>"
                        "<ul class='link-list'><li><a href='/social/m1-name'>Photo community ↗</a></li>"
                        "<li><a href='/'>Sandbox index ↗</a></li></ul></article>")
            elif page["kind"] == "directory":
                html = (f"<section class='article-head'><span class='eyebrow'>People index · fake listing</span>"
                        f"<h1>{title}</h1><p>Preview a public listing and check its context before deciding if it is yours.</p></section>"
                        "<div class='directory-layout'><aside class='filter-panel'><h2>Directory filters</h2>"
                        "<p>All regions</p><p>Public records</p><p>Recently indexed</p></aside>"
                        f"<article class='listing-card'><div class='listing-head'><span class='listing-icon' aria-hidden='true'>DL</span>"
                        f"<div><span class='eyebrow'>Listing 01</span><h2>{title}</h2></div></div>"
                        f"<table><tbody><tr><th scope='row'>Listing</th><td>{title}</td></tr>"
                        f"<tr><th scope='row'>Details</th><td>{body}</td></tr>"
                        "<tr><th scope='row'>Source</th><td>Local demonstration record</td></tr>"
                        "</tbody></table></article></div>")
            elif page["kind"] == "news":
                html = ("<article class='news-article'><span class='eyebrow'>The Local Ledger · Blog</span>"
                        f"<h1>{title}</h1><p class='article-deck'>A short profile from the sandbox's invented archive.</p>"
                        "<div class='byline'>By Sandbox Editorial · October 2026 · 3 min read</div>"
                        "<div class='article-rule'></div><p>Public biography details sometimes stay indexed long after publication.</p>"
                        f"<p>{body}</p><p>This article is invented for a local privacy audit demo.</p></article>")
            else:
                html = ("<section class='article-head'><span class='eyebrow'>Local paste archive · simulated</span>"
                        f"<h1>{title}</h1><p>Old posts can contain context that needs careful review.</p></section>"
                        "<div class='paste-panel'><div class='paste-toolbar'><span>PUBLIC POST</span>"
                        "<span>text/plain · archived</span></div>"
                        f"<pre>FORUM POST\n{title}\n{body}</pre></div>"
                        "<div class='thread-note'>This local paste is fictional and cannot be edited from this page.</div>")
            self.send(200, page_shell(title, page["kind"], html))
            return
        self.send(404, "Not found")


if __name__ == "__main__":
    print("Sandbox fake web: http://localhost:9000")
    ThreadingHTTPServer(("127.0.0.1", 9000), Handler).serve_forever()
