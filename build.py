#!/usr/bin/env python3
"""Build a dependency-free static site from the original, versioned content."""

from __future__ import annotations

import argparse
import json
import math
import re
import shutil
from html import escape, unescape
from pathlib import Path
from urllib.parse import quote, urlsplit

ROOT = Path(__file__).resolve().parent
SITE = json.loads((ROOT / "source" / "site.json").read_text(encoding="utf-8"))
PAGES = {page["path"]: page for page in SITE["pages"]}
OUTPUT = ROOT / "public"
ORIGIN = SITE["origin"]
TITLE_OVERRIDES = {"/ueber-mich": "Über mich | DJ Training"}

THEME_SCRIPT = """(() => {
    const param = new URLSearchParams(window.location.search).get("scoutTheme");
    const theme =
      param || (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
    document.documentElement.setAttribute("data-theme", theme);
  })();"""
THEME_CSS = (ROOT / "assets" / "site.css").read_text(encoding="utf-8").split("\n\n* {", 1)[0]

NAV = [
    ("/", "Home"),
    ("/ueber-mich", "Über mich"),
    ("/angebot", "Angebot"),
    ("/trainingszeiten", "Trainingszeiten"),
    ("/kundenstimmen", "Kundenstimmen"),
    ("/kontakt", "Kontakt"),
]
SERVICES = [
    ("/personal-training", "Personal Training"),
    ("/gruppentraining", "Gruppentraining"),
    ("/ernährungscoaching", "Ernährung"),
]

HREF_OVERRIDES = {
    "comp-lpdwyl434": {
        "https://www.facebook.com/privacy/policy.": "https://www.facebook.com/privacy/policy/",
        "http://www.google.de/intl/de/policies/privacy.": "https://policies.google.com/privacy?hl=de",
        "https://de.wix.com/about/privacy.": "https://de.wix.com/about/privacy",
    },
    "comp-lpdwi9ak": {
        "https://www.facebook.com/DJTrainingFitnessStudioJuratovic/notifications/?section=activity_feed&subsection=recommendation&ref=notif&target_story=S%3A_I1411387729%3A10218965542115472":
            "https://www.facebook.com/DJTrainingFitnessStudioJuratovic/",
    },
}


def attr(value):
    return escape(str(value), quote=True)


def plain(value):
    return unescape(re.sub(r"<[^>]*>", "", value))


def normalized(value):
    return re.sub(r"\s+", " ", value.replace("\u200b", "").replace("\ufeff", "")).strip()


def paragraphs(value):
    return re.findall(r"<p>.*?</p>", value, re.S)


def tidy(value):
    return re.sub(r"<p>[\s\u200b\u00a0\ufeff]*(?:<br>[\s\u200b\u00a0\ufeff]*)*</p>", "", value)


def heading(value, level):
    return re.sub(r"</?h[1-6]>", lambda m: f"</h{level}>" if m[0].startswith("</") else f"<h{level}>", value)


def source_html(event):
    value = event["html"]
    for original, replacement in HREF_OVERRIDES.get(event["id"], {}).items():
        value = value.replace(f'href="{attr(original)}"', f'href="{attr(replacement)}"')
    return value


def text(event, css="", level=None):
    value = tidy(source_html(event))
    if level:
        value = heading(value, level)
    return f'<div data-source-id="{attr(event["id"])}" class="copy {attr(css)}">{value}</div>'


def derivative_widths(width):
    return [candidate for candidate in (400, 600, 800, 1200, 1600) if candidate < width] + [width]


def image_sizes(role, dimensions):
    width, height = dimensions
    ratio = width / height
    if role == "hero":
        return f"(max-width: 760px) max(calc(100vw - 40px), {math.ceil(390 * ratio)}px), (max-width: 1100px) {math.ceil(530 * ratio)}px, {math.ceil(590 * ratio)}px"
    if role == "about":
        return f"(max-width: 760px) max(calc(100vw - 40px), {math.ceil(420 * ratio)}px), max(min(50vw, 624px), {math.ceil(570 * ratio)}px)"
    if role == "portrait":
        return "(max-width: 760px) min(calc(100vw - 40px), 420px), min(50vw, 624px)"
    return f"(max-width: 760px) max(calc(100vw - 40px), {math.ceil(155 * ratio)}px), max(min(50vw, 624px), {math.ceil(220 * ratio)}px)"


def image(event, css="", eager=False, role="cover"):
    alt = event["alt"]
    # Wix's filename-based alt values convey no useful description.
    if re.search(r"\.(?:jpg|jpeg|png)$", alt, re.I):
        alt = "Diana Juratovic im Studio" if "d256944" in event["src"] or "f1d8f5b" in event["src"] else "DJ Training Fitnessstudio"
    loading = 'fetchpriority="high" loading="eager"' if eager else 'loading="lazy" decoding="async"'
    dimensions = IMAGE_DIMENSIONS.get(event["src"], (1200, 800))
    srcset = ", ".join(
        f'{event["src"][:-4]}-{width}.webp {width}w'
        for width in derivative_widths(dimensions[0])
    )
    return f'<picture><source type="image/webp" srcset="{attr(srcset)}" sizes="{attr(image_sizes(role, dimensions))}"><img class="{attr(css)}" src="{attr(event["src"])}" alt="{attr(alt)}" width="{dimensions[0]}" height="{dimensions[1]}" {loading}></picture>'


def href(value):
    parts = urlsplit(value)
    if parts.scheme == "mailto":
        return "mailto:" + parts.path + ("?" + quote(parts.query, safe="=&") if parts.query else "")
    return value


def action(event, css="button", target=None):
    return f'<a class="{attr(css)}" href="{attr(href(target or event["href"]))}">{escape(normalized(event["text"]))}</a>'


def nav_link(path, label, current, css=""):
    selected = ' aria-current="page"' if path == current else ""
    return f'<a class="{css}" href="{attr(path)}"{selected}>{escape(label)}</a>'


def header(current):
    links = []
    for path, label in NAV:
        if path == "/angebot":
            sub = "".join(nav_link(p, title, current) for p, title in [("/angebot", "Angebot"), *SERVICES])
            links.append(f'<details class="nav-services"><summary>Angebot</summary><div class="nav-submenu">{sub}</div></details>')
        else:
            links.append(nav_link(path, label, current, "nav-contact" if path == "/kontakt" else ""))
    return f"""
    <a class="skip-link" href="#inhalt">Weiter zum Hauptinhalt</a>
    <header class="site-header">
      <div class="header-inner">
        <a class="wordmark" href="/" aria-label="DJ Training – Home"><span class="wordmark-dj">DJ<span aria-hidden="true">.</span></span><span class="wordmark-name">TRAINING</span></a>
        <button class="menu-toggle" type="button" aria-expanded="false" aria-controls="navigation">Menü <span aria-hidden="true">☰</span></button>
        <nav id="navigation" aria-label="Hauptnavigation">{"".join(links)}</nav>
      </div>
    </header>"""


def footer(current):
    original = SITE["footer"]
    contact = text(original[0], "footer-contact")
    trial = text(original[1], "footer-trial")
    social = text(original[2], "footer-social-label")
    icons = [
        ("https://www.instagram.com/djs_training2014/", "Instagram", "40898a93cfff4578b1779073137eb1b4.png"),
        ("https://www.facebook.com/DJTrainingFitnessStudioJuratovic/", "Facebook", "aebe5b6fd55f471a936c72ff2c8289d7.png"),
    ]
    socials = "".join(f'<a href="{u}"><img src="/assets/images/{f}" alt="" width="24" height="24" loading="lazy">{label}</a>' for u, label, f in icons)
    return f"""
    <footer class="site-footer">
      <div class="footer-grid wrap">
        {contact}
        <div>{trial}<a class="text-link" href="mailto:info@dj-training.com?subject=Kontaktanfrage%20-%20DJ%20Training">info@dj-training.com</a></div>
        <div>{social}<div class="social-links">{socials}</div></div>
      </div>
      <div class="footer-bottom wrap">
        {text(original[4])}
        <nav aria-label="Rechtliches">{text(original[3])}</nav>
        <a class="back-top" href="#oben" aria-label="Zurück nach oben">↑</a>
      </div>
    </footer>"""


def offers(events, start):
    cards = []
    for number, (path, _) in enumerate(SERVICES):
        index = start + number * 2
        cards.append(f"""
        <article class="offer-card">
          <span class="offer-number" aria-hidden="true">0{number + 1}</span>
          {text(events[index], "offer-title")}
          {action(events[index + 1], "text-link")}
        </article>""")
    return '<div class="offer-grid">' + "".join(cards) + "</div>"


def home(events):
    return f"""
      <section class="home-hero wrap" aria-labelledby="home-title">
        <div class="hero-copy">
          {text(events[2], "eyebrow")}
          <div id="home-title">{text(events[1], "hero-name")}</div>
          {text(events[3], "hero-intro")}
          <div class="actions">{action(events[4])}{action(events[5], "button button-secondary")}</div>
        </div>
        <div class="hero-photo">{image(events[0], eager=True, role="hero")}<span class="photo-caption">DJ Training · Buchs AG</span></div>
      </section>
      <section class="manifesto wrap">{text(events[6])}</section>
      <section class="about-home wrap">
        <div class="about-photo">{image(events[7], role="about")}</div>
        <div class="about-copy">
          {text(events[8], "section-title")}
          {text(events[9], "lead")}
          {text(events[10])}
          {action(events[11], "text-link")}
        </div>
      </section>
      <section class="offers-section wrap">
        <div class="section-intro">{text(events[12], "section-title")}{text(events[13])}</div>
        {offers(events, 14)}
      </section>"""


def page_hero(events, path):
    title = next(e for e in events if e["type"] == "text")
    photo = next((e for e in events if e["type"] == "image"), None)
    return f"""
      <section class="page-hero wrap {"page-hero-plain" if not photo else ""}">
        <div><p class="eyebrow"><a href="/">DJ Training</a><span aria-hidden="true"> / </span>{escape(dict(NAV).get(path, dict(SERVICES).get(path, "DJ Training")))}</p>{text(title, "page-title", level=1)}</div>
        {image(photo, "page-cover", eager=True) if photo else ""}
      </section>"""


def price_panel(event):
    nodes = paragraphs(event["html"])
    rows = []
    first = True
    for node in nodes:
        if not normalized(plain(node)):
            continue
        if first:
            rows.append(re.sub(r"</?p>", lambda m: "</h3>" if m[0].startswith("</") else "<h3>", node))
            first = False
        else:
            rows.append(node)
    rows_html = "\n".join(rows)
    return f'<div class="price-panel" data-source-id="{attr(event["id"])}">{rows_html}</div>'


def personal(events):
    jumps = [("individuell", 3), ("hiit", 5), ("vibrationstraining", 7)]
    cards = []
    for target, index in jumps:
        cards.append(f'<div class="training-option">{text(events[index], "offer-title")}{action(events[index + 1], "text-link", "/personal-training#" + target)}</div>')
    sections = []
    for number, (target, heading_index) in enumerate([("individuell", 9), ("hiit", 13), ("vibrationstraining", 17)]):
        sections.append(f"""
        <section id="{target}" class="training-section">
          <div class="training-section-title"><span class="section-number" aria-hidden="true">0{number + 1}</span>{text(events[heading_index], "section-title", level=2)}</div>
          <div class="training-columns">
            {text(events[heading_index + 1], "prose training-prose")}
            <aside class="training-aside">{price_panel(events[heading_index + 2])}{action(events[heading_index + 3])}</aside>
          </div>
        </section>""")
    return f"""
      <div class="wrap">{text(events[2], "service-intro prose")}
        <nav class="training-options" aria-label="Trainingsarten">{"".join(cards)}</nav>
        {"".join(sections)}
      </div>"""


def group(events):
    return f"""
      <div class="wrap service-layout">
        {text(events[2], "prose service-prose")}
        <aside class="service-aside">
          <div class="schedule-panel">{text(events[3])}</div>
          {price_panel(events[4])}
          {action(events[5])}
        </aside>
      </div>"""


def nutrition(events):
    return f"""
      <div class="wrap service-layout">
        {text(events[2], "prose service-prose")}
        <aside class="service-aside">{price_panel(events[3])}{action(events[4])}</aside>
      </div>"""


def about(events):
    return f"""
      <div class="wrap about-layout">
        <div class="about-portrait">{image(events[3], eager=True, role="portrait")}</div>
        <div>{text(events[2], "prose about-intro")}{text(events[4], "prose")}
          <section class="qualifications">{text(events[5], "section-title", level=2)}{text(events[6], "prose")}</section>
        </div>
      </div>"""


def testimonials(events):
    # Two blank paragraphs separate testimonials in the original document.
    groups, current, blanks = [], [], 0
    for node in paragraphs(source_html(events[2])):
        if not normalized(plain(node)):
            blanks += 1
            continue
        if blanks >= 2 and current:
            groups.append(current)
            current = []
        current.append(node)
        blanks = 0
    if current:
        groups.append(current)
    blocks = []
    for group_nodes in groups:
        last_text = normalized(plain(group_nodes[-1]))
        attribution = len(group_nodes) > 1 and len(last_text) < 70
        if attribution:
            group_nodes[-1] = group_nodes[-1].replace("<p>", '<p class="attribution">', 1)
        blocks.append('<article class="testimonial">' + "\n".join(group_nodes) + "</article>")
    blocks_html = "\n".join(blocks)
    return f"""
      <div class="wrap testimonials-layout">
        <div class="testimonial-list" data-source-id="{attr(events[2]["id"])}">{blocks_html}</div>
        <aside class="feedback-panel">
          {text(events[3], "section-title")}
          <a class="button" href="mailto:info@dj-training.com?subject=Feedback%20-%20DJ%20Training">Feedback per E-Mail</a>
          <p class="action-note">Dein E-Mail-Programm wird geöffnet. Es wird nichts automatisch versendet.</p>
        </aside>
      </div>"""


def contact(events):
    return f"""
      <div class="wrap contact-layout">
        <div class="contact-details">
          {text(events[2], "contact-address")}
          <a class="contact-phone" href="tel:+41786112479">{text(events[3])}</a>
          {text(events[4], "contact-email")}
          <button class="button button-secondary copy-email" type="button" hidden>E-Mail-Adresse kopieren</button>
          <p class="copy-email-status" role="status" aria-live="polite"></p>
        </div>
        <section class="contact-action">
          <h2>E-Mail schreiben</h2>
          <a class="button" href="mailto:info@dj-training.com?subject=Kontaktanfrage%20-%20DJ%20Training">info@dj-training.com <span aria-hidden="true">↗</span></a>
          <p>Dein E-Mail-Programm wird geöffnet. Es wird nichts automatisch versendet.</p>
          <p>Alternativ kannst du die Adresse kopieren und in deinem E-Mail-Dienst verwenden.</p>
          <a class="text-link" href="tel:+41786112479">Anrufen: +41 78 611 24 79</a>
        </section>
      </div>"""


def times(events):
    return f'<div class="wrap"><div class="times-content">{text(events[2], "prose")}</div></div>'


def content(page):
    events, path = page["events"], page["path"]
    if path == "/":
        return home(events)
    hero = page_hero(events, path)
    renderers = {
        "/personal-training": personal, "/gruppentraining": group,
        "/ernährungscoaching": nutrition, "/ueber-mich": about,
        "/kundenstimmen": testimonials, "/kontakt": contact,
        "/trainingszeiten": times,
    }
    if path == "/angebot":
        return hero + f'<section class="wrap offers-page">{text(events[2], "prose")}{offers(events, 3)}</section>'
    if path in renderers:
        return hero + renderers[path](events)
    return hero + '<div class="wrap legal-layout">' + text(events[-1], "prose legal-prose") + "</div>"


def social_meta(page, origin, meta):
    keep = ("og:title", "og:description", "og:type", "og:site_name", "og:locale", "twitter:card", "twitter:title", "twitter:description", "fb:admins", "fb_admins_meta_tag", "facebook-domain-verification")
    tags = []
    for key in keep:
        if meta.get(key):
            attribute = "name" if key.startswith("twitter:") or key in ("fb_admins_meta_tag", "facebook-domain-verification") else "property"
            tags.append(f'<meta {attribute}="{key}" content="{attr(meta[key])}">')
    image_url = unquote_image(meta["og:image"])
    photo_path = SITE["images"][image_url]
    width, height = IMAGE_DIMENSIONS[photo_path]
    tags.extend([
        f'<meta property="og:url" content="{attr(origin + quote(page["path"], safe="/"))}">',
        f'<meta property="og:image" content="{attr(origin + photo_path)}">',
        f'<meta property="og:image:width" content="{width}">',
        f'<meta property="og:image:height" content="{height}">',
        f'<meta name="twitter:image" content="{attr(origin + photo_path)}">',
    ])
    return "\n".join(tags)


def unquote_image(value):
    from urllib.parse import unquote
    return unquote(re.match(r"https://static\.wixstatic\.com/media/[^/?]+", value)[0])


def structured_data(page, origin):
    def relocate(value):
        if isinstance(value, dict):
            return {key: relocate(child) for key, child in value.items()}
        if isinstance(value, list):
            return [relocate(child) for child in value]
        if isinstance(value, str) and value.startswith("https://static.wixstatic.com/media/"):
            return origin + SITE["images"][unquote_image(value)]
        if isinstance(value, str) and value.startswith(ORIGIN):
            return origin + value[len(ORIGIN):]
        return value

    return "\n".join(
        '<script type="application/ld+json">' + json.dumps(relocate(schema), ensure_ascii=False).replace("<", "\\u003c") + "</script>"
        for schema in page.get("schemas", [])
    )


def layout(page, production=False, origin=ORIGIN):
    meta, path = page["meta"], page["path"]
    if path in TITLE_OVERRIDES:
        meta = {**meta, **dict.fromkeys(("title", "og:title", "twitter:title"), TITLE_OVERRIDES[path])}
    preview = "" if production else '<div class="preview-notice" role="region" aria-label="Lokale Vorschau">Lokale Vorschau · Nicht zur Veröffentlichung freigegeben</div>'
    canonical = origin + quote(path, safe="/")
    robots = "index,follow" if production else "noindex,nofollow"
    return f"""<!doctype html>
<html lang="de-CH" id="oben">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<script>{THEME_SCRIPT}</script>
<title>{escape(meta["title"])}</title>
<meta name="description" content="{attr(meta.get("description", ""))}">
<meta name="robots" content="{robots}">
<link rel="canonical" href="{attr(canonical)}">
{social_meta(page, origin, meta)}
{structured_data(page, origin)}
{"".join(f'<link rel="{attr(icon["rel"])}" href="{attr(icon["href"])}" type="image/png">' for icon in page.get("icons", []))}
<style>{THEME_CSS}</style>
<link rel="stylesheet" href="/assets/site.css">
<script src="/assets/site.js" defer></script>
</head>
<body>
{header(path)}
<main id="inhalt" tabindex="-1">{content(page)}</main>
{footer(path)}
{preview}
</body>
</html>
"""


def build(production=False, origin=ORIGIN):
    origin = origin.rstrip("/")
    parsed = urlsplit(origin)
    if parsed.scheme != "https" or not parsed.netloc or parsed.path:
        raise ValueError("--origin must be an HTTPS origin without a path.")
    OUTPUT.mkdir(exist_ok=True)
    shutil.copytree(ROOT / "assets", OUTPUT / "assets", dirs_exist_ok=True)
    for path, page in PAGES.items():
        target = OUTPUT / path.strip("/") / "index.html" if path != "/" else OUTPUT / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(layout(page, production, origin), encoding="utf-8")
    not_found = {
        "path": "/404", "meta": {"title": "Seite nicht gefunden | DJ Training"},
        "events": [],
    }
    home_html = layout(PAGES["/"], production, origin)
    error_content = '<section class="wrap not-found"><p class="eyebrow">404</p><h1>Seite nicht gefunden.</h1><a class="button" href="/">Zur Startseite</a></section>'
    error_html = re.sub(r'<main id="inhalt" tabindex="-1">.*?</main>', f'<main id="inhalt" tabindex="-1">{error_content}</main>', home_html, flags=re.S)
    error_html = error_html.replace(escape(PAGES["/"]["meta"]["title"]), escape(not_found["meta"]["title"]))
    error_html = error_html.replace(header("/"), header("/404"))
    error_html = re.sub(r'<script type="application/ld\+json">.*?</script>', "", error_html, flags=re.S)
    error_html = re.sub(r'<meta (?:property="og:[^"]*"|name="twitter:[^"]*")[^>]*>', "", error_html)
    error_html = re.sub(r'<link rel="canonical"[^>]+>', "", error_html)
    error_html = re.sub(r'<meta name="robots"[^>]+>', '<meta name="robots" content="noindex,nofollow">', error_html)
    (OUTPUT / "404.html").write_text(error_html, encoding="utf-8")
    sitemap_urls = "".join(f"<url><loc>{escape(origin + (p if p != '/' else '/'))}</loc></url>" for p in PAGES)
    (OUTPUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">' + sitemap_urls + "</urlset>\n", encoding="utf-8")
    robots = f"User-agent: *\nAllow: /\nSitemap: {origin}/sitemap.xml\n" if production else "User-agent: *\nDisallow: /\n"
    (OUTPUT / "robots.txt").write_text(robots, encoding="utf-8")
    (OUTPUT / ".nojekyll").touch()
    print(f"Built {len(PAGES)} pages in {OUTPUT} ({'production' if production else 'local preview; noindex'}).")


def jpeg_dimensions(path):
    data = path.read_bytes()
    if data[:2] != b"\xff\xd8":
        raise ValueError(f"Expected JPEG: {path}")
    offset = 2
    while offset < len(data):
        if data[offset] != 255:
            raise ValueError(f"Invalid JPEG marker: {path}")
        while data[offset] == 255:
            offset += 1
        marker = data[offset]
        offset += 1
        size = int.from_bytes(data[offset:offset + 2], "big")
        if marker in (0xC0, 0xC1, 0xC2):
            return (int.from_bytes(data[offset + 5:offset + 7], "big"), int.from_bytes(data[offset + 3:offset + 5], "big"))
        offset += size
    raise ValueError(f"No JPEG dimensions: {path}")


IMAGE_DIMENSIONS = {
    "/" + str(path.relative_to(ROOT)): jpeg_dimensions(path)
    for path in (ROOT / "assets" / "images").glob("*.jpg")
}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--production", action="store_true", help="Enable indexing only after reviewing privacy text and deployment settings.")
    parser.add_argument("--origin", default=ORIGIN, help="Final canonical HTTPS origin; defaults to the existing domain.")
    args = parser.parse_args()
    build(args.production, args.origin)
