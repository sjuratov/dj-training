#!/usr/bin/env python3
"""Capture owner-authorized public content; never used by the local website."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html import escape
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "source"
ASSETS = ROOT / "assets" / "images"
ORIGIN = "https://www.dj-training.com"
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}


class Node:
    def __init__(self, tag="", attrs=None, parent=None):
        self.tag = tag
        self.attrs = dict(attrs or [])
        self.parent = parent
        self.children = []

    def descendants(self):
        for child in self.children:
            if isinstance(child, Node):
                yield child
                yield from child.descendants()

    def text(self):
        return "".join(c.text() if isinstance(c, Node) else c for c in self.children)

    def within(self, tag):
        parent = self.parent
        while parent:
            if parent.tag == tag:
                return True
            parent = parent.parent
        return False


class Document(HTMLParser):
    def __init__(self, text):
        super().__init__(convert_charrefs=True)
        self.root = Node("document")
        self.current = self.root
        self.feed(text)

    def handle_starttag(self, tag, attrs):
        node = Node(tag, attrs, self.current)
        self.current.children.append(node)
        if tag not in VOID:
            self.current = node

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        node = self.current
        while node.parent:
            if node.tag == tag:
                self.current = node.parent
                return
            node = node.parent

    def handle_data(self, text):
        self.current.children.append(text)


def fetch(url):
    parts = urllib.parse.urlsplit(url)
    safe_url = urllib.parse.urlunsplit((
        parts.scheme, parts.netloc,
        urllib.parse.quote(urllib.parse.unquote(parts.path), safe="/%"),
        parts.query, "",
    ))
    request = urllib.request.Request(safe_url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; DJTrainingContentMigration/1.0; owner-authorized)",
        "Accept-Encoding": "identity",
    })
    with urllib.request.urlopen(request, timeout=40) as response:
        return response.read(), response.headers.get("Content-Type", "")


def local_link(href):
    parts = urllib.parse.urlsplit(href)
    if parts.netloc in ("www.dj-training.com", "dj-training.com"):
        return urllib.parse.urlunsplit(("", "", urllib.parse.unquote(parts.path) or "/", parts.query, parts.fragment))
    return href


def clean_html(node):
    if isinstance(node, str):
        return escape(node)
    inner = "".join(clean_html(c) for c in node.children)
    if node.tag in ("script", "style", "iframe"):
        return ""
    allowed = {"h1", "h2", "h3", "h4", "h5", "h6", "p", "strong", "b", "em", "i", "u", "s", "ul", "ol", "li", "br", "a", "table", "thead", "tbody", "tr", "td", "th", "blockquote", "sup", "sub"}
    if node.tag not in allowed:
        return inner
    attrs = ""
    if node.tag == "a" and node.attrs.get("href"):
        attrs = ' href="' + escape(local_link(node.attrs["href"]), quote=True) + '"'
    if node.tag == "br":
        return "<br>"
    return f"<{node.tag}{attrs}>{inner}</{node.tag}>"


def has_text(value):
    return bool(re.sub(r"[\s\u200b\u00a0\ufeff]+", "", value))


def image_source(url):
    match = re.match(r"(https://static\.wixstatic\.com/media/[^/?]+)", url)
    return urllib.parse.unquote(match.group(1)) if match else url


def capture(from_snapshots=False):
    SOURCE.mkdir(parents=True, exist_ok=True)
    ASSETS.mkdir(parents=True, exist_ok=True)
    previous = json.loads((SOURCE / "site.json").read_text(encoding="utf-8")) if from_snapshots else None
    if previous:
        urls = [page["url"] for page in previous["pages"]]
    else:
        sitemap, _ = fetch(ORIGIN + "/pages-sitemap.xml")
        urls = [n.text for n in ET.fromstring(sitemap).iter() if n.tag.endswith("}loc")]
    pages = []
    image_map = {}
    footer = []

    def register_image(url):
        remote = image_source(url)
        if remote not in image_map:
            filename = urllib.parse.unquote(remote.rsplit("/", 1)[-1])
            image_map[remote] = "/assets/images/" + filename
        return image_map[remote]

    for url in urls:
        path = urllib.parse.unquote(urllib.parse.urlsplit(url).path) or "/"
        snapshot_name = (path.strip("/") or "home") + ".html"
        if from_snapshots:
            raw = (SOURCE / snapshot_name).read_bytes()
        else:
            raw, _ = fetch(url)
            (SOURCE / snapshot_name).write_bytes(raw)
        nodes = list(Document(raw.decode("utf-8")).root.descendants())
        events = []
        metadata = {}
        schemas = []
        icons = []
        for node in nodes:
            if node.tag == "title":
                metadata["title"] = node.text()
            if node.tag == "meta":
                key = node.attrs.get("name") or node.attrs.get("property")
                if key:
                    metadata[key] = node.attrs.get("content", "")
                    if key in ("og:image", "twitter:image") and node.attrs.get("content"):
                        register_image(node.attrs["content"])
            if node.tag == "link" and node.attrs.get("rel") == "canonical":
                metadata["canonical"] = node.attrs.get("href", "")
            if node.tag == "link" and "icon" in node.attrs.get("rel", ""):
                icons.append({"rel": node.attrs["rel"], "href": register_image(node.attrs["href"])})
            if node.tag == "script" and node.attrs.get("type") == "application/ld+json":
                schema = json.loads(node.text())
                schemas.append(schema)
                if isinstance(schema, dict) and isinstance(schema.get("image"), str):
                    register_image(schema["image"])
            if "wixui-rich-text" in node.attrs.get("class", "").split():
                if not has_text(node.text()):
                    continue
                event = {"type": "text", "id": node.attrs.get("id"), "html": clean_html(node), "text": node.text()}
                if node.within("main"):
                    events.append(event)
                elif node.within("footer") and path == "/":
                    footer.append(event)
            if node.tag == "img" and node.attrs.get("src"):
                remote = image_source(node.attrs["src"])
                register_image(remote)
                image = {
                    "type": "image", "src": image_map[remote], "original": remote,
                    "alt": node.attrs.get("alt", ""),
                    "width": node.attrs.get("width"), "height": node.attrs.get("height"),
                }
                if node.within("main"):
                    events.append(image)
            if node.tag == "a" and "wixui-button" in node.attrs.get("class", ""):
                if node.within("main") and has_text(node.text()):
                    events.append({"type": "link", "text": node.text(), "href": local_link(node.attrs.get("href", ""))})
        pages.append({
            "path": path, "url": url, "sha256": hashlib.sha256(raw).hexdigest(),
            "meta": metadata, "events": events, "schemas": schemas, "icons": icons,
        })
        print(path, len(events), "content units", flush=True)
        time.sleep(0.1)
    for remote, local in image_map.items():
        target = ROOT / local.lstrip("/")
        if not target.exists():
            image, content_type = fetch(remote)
            if not content_type.startswith("image/"):
                raise ValueError(f"Not an image: {remote}: {content_type}")
            target.write_bytes(image)
        print("image", target.name, target.stat().st_size, flush=True)
    result = {
        "origin": ORIGIN, "captured": previous["captured"] if previous else time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pages": pages, "footer": footer, "images": image_map,
    }
    (SOURCE / "site.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Saved original HTML, structured content and local images.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-snapshots", action="store_true", help="Re-extract saved HTML without recrawling or changing the baseline.")
    capture(parser.parse_args().from_snapshots)
