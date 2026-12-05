import hashlib
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import build
from capture import Document


def nodes(html):
    return list(Document(html).root.descendants())


def meaningful(text):
    return build.normalized(text)


def output_path(path):
    return build.OUTPUT / path.strip("/") / "index.html" if path != "/" else build.OUTPUT / "index.html"


def title_surfaces(output):
    return {
        "title": [n.text() for n in output if n.tag == "title"],
        **{
            name: [n.attrs["content"] for n in output if n.tag == "meta" and (n.attrs.get("name") or n.attrs.get("property")) == name]
            for name in ("og:title", "twitter:title")
        },
    }


def webp_dimensions(path):
    data = path.read_bytes()
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        raise ValueError(f"Not a WebP image: {path}")
    if data[12:16] == b"VP8X":
        return (int.from_bytes(data[24:27], "little") + 1, int.from_bytes(data[27:30], "little") + 1)
    if data[12:16] == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        return (int.from_bytes(data[26:28], "little") & 0x3fff, int.from_bytes(data[28:30], "little") & 0x3fff)
    raise ValueError(f"Unexpected WebP format: {path}")


class ContentReferenceTests(unittest.TestCase):
    def test_reordered_events_and_footer_render_identically(self):
        for path, page in build.PAGES.items():
            with self.subTest(path=path):
                reordered = {**page, "events": list(reversed(page["events"]))}
                self.assertEqual(build.content(reordered), build.content(page))
        original = build.footer("/")
        with patch.dict(build.SITE, {"footer": list(reversed(build.SITE["footer"]))}):
            self.assertEqual(build.footer("/"), original)

    def test_missing_and_duplicate_references_fail_with_context(self):
        for path, name in (("/", "hero_name"), ("/angebot", "cover"), ("/gruppentraining", "action"), ("footer", "legal")):
            events = build.SITE["footer"] if path == "footer" else build.PAGES[path]["events"]
            selected = build.content_block(events, path, name)
            for label, changed in (
                ("missing", [event for event in events if event is not selected]),
                ("duplicate", [*events, selected.copy()]),
            ):
                with self.subTest(path=path, name=name, case=label):
                    with self.assertRaisesRegex(ValueError, rf"{path}: block '{name}'.*expected 1 identical match"):
                        build.content_block(changed, path, name)
        with self.assertRaisesRegex(ValueError, "/kontakt: no reference defined for block 'unknown'"):
            build.content_block(build.PAGES["/kontakt"]["events"], "/kontakt", "unknown")

    def test_identical_personal_training_links_require_exact_multiplicity(self):
        path, name = "/personal-training", "option_link"
        events = build.PAGES[path]["events"]
        selected = build.content_block(events, path, name)
        matches = [event for event in events if event == selected]
        self.assertEqual(len(matches), 3)
        for changed in (
            events[:events.index(matches[0])] + events[events.index(matches[0]) + 1:],
            [*events, selected.copy()],
            [event if event is not matches[0] else {**event, "extra": "different"} for event in events],
        ):
            with self.subTest(changed=changed):
                with self.assertRaisesRegex(ValueError, "/personal-training: block 'option_link'.*expected 3 identical match"):
                    build.content_block(changed, path, name)


class StaticSiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build.build()
        cls.documents = {
            path: nodes(output_path(path).read_text(encoding="utf-8"))
            for path in build.PAGES
        }

    def test_complete_source_text_preserved(self):
        count = 0
        for path, page in build.PAGES.items():
            output = self.documents[path]
            mapped = {n.attrs["data-source-id"]: n for n in output if "data-source-id" in n.attrs}
            for event in page["events"]:
                if event["type"] != "text":
                    continue
                # The Wix form is intentionally replaced, not simulated.
                if path == "/kontakt" and event["text"] == "Kontaktformular":
                    continue
                with self.subTest(path=path, original_id=event["id"]):
                    self.assertIn(event["id"], mapped)
                    self.assertEqual(meaningful(event["text"]), meaningful(mapped[event["id"]].text()))
                    count += 1
        self.assertGreater(count, 50)

    def test_footer_text_preserved_on_every_page(self):
        for path, output in self.documents.items():
            mapped = {n.attrs["data-source-id"]: n for n in output if "data-source-id" in n.attrs}
            for event in build.SITE["footer"]:
                with self.subTest(path=path, original_id=event["id"]):
                    self.assertEqual(meaningful(event["text"]), meaningful(mapped[event["id"]].text()))

    def test_embedded_links_preserved_with_approved_exceptions(self):
        exceptions = {
            ("/datenschutz", "comp-lpdwyl434", "https://www.facebook.com/privacy/policy."):
                "https://www.facebook.com/privacy/policy/",
            ("/datenschutz", "comp-lpdwyl434", "http://www.google.de/intl/de/policies/privacy."):
                "https://policies.google.com/privacy?hl=de",
            ("/datenschutz", "comp-lpdwyl434", "https://de.wix.com/about/privacy."):
                "https://de.wix.com/about/privacy",
            ("/kundenstimmen", "comp-lpdwi9ak", "https://www.facebook.com/DJTrainingFitnessStudioJuratovic/notifications/?section=activity_feed&subsection=recommendation&ref=notif&target_story=S%3A_I1411387729%3A10218965542115472"):
                "https://www.facebook.com/DJTrainingFitnessStudioJuratovic/",
        }
        found = set()
        for path, page in build.PAGES.items():
            mapped = {n.attrs["data-source-id"]: n for n in self.documents[path] if "data-source-id" in n.attrs}
            for event in page["events"] + build.SITE["footer"]:
                if event["type"] != "text" or event["id"] not in mapped:
                    continue
                original = [n for n in nodes(event["html"]) if n.tag == "a"]
                actual = [n for n in mapped[event["id"]].descendants() if n.tag == "a"]
                with self.subTest(path=path, original_id=event["id"]):
                    self.assertEqual(len(actual), len(original))
                    for source, rendered in zip(original, actual):
                        key = (path, event["id"], source.attrs["href"])
                        if key in exceptions:
                            found.add(key)
                        self.assertEqual(rendered.attrs["href"], exceptions.get(key, source.attrs["href"]))
                        self.assertEqual(rendered.text(), source.text())
        self.assertEqual(found, set(exceptions))

    def test_original_actions_preserved(self):
        for path, page in build.PAGES.items():
            anchors = [n for n in self.documents[path] if n.tag == "a"]
            for event in page["events"]:
                if event["type"] != "link":
                    continue
                matches = [
                    n for n in anchors
                    if meaningful(n.text()) == meaningful(event["text"])
                    and unquote(n.attrs["href"]).split("#")[0] == unquote(event["href"]).split("#")[0]
                ]
                with self.subTest(path=path, action=event["text"].strip()):
                    self.assertTrue(matches)

    def test_contact_copy_control_and_existing_actions(self):
        output = self.documents["/kontakt"]
        details = next(n for n in output if n.attrs.get("class") == "copy contact-email")
        address = next(n for n in details.descendants() if n.tag == "a")
        self.assertEqual(address.text(), build.PAGES["/kontakt"]["events"][4]["text"])
        self.assertTrue(address.attrs["href"].startswith("mailto:"))
        links = [n.attrs["href"] for n in output if n.tag == "a"]
        self.assertIn("tel:+41786112479", links)
        self.assertIn("mailto:info@dj-training.com?subject=Kontaktanfrage%20-%20DJ%20Training", links)
        button = next(n for n in output if "copy-email" in n.attrs.get("class", "").split())
        self.assertEqual(button.tag, "button")
        self.assertEqual(button.attrs["type"], "button")
        self.assertIn("hidden", button.attrs)
        self.assertEqual(button.text(), "E-Mail-Adresse kopieren")
        status = next(n for n in output if n.attrs.get("class") == "copy-email-status")
        self.assertEqual(status.attrs.get("role"), "status")
        self.assertEqual(status.attrs.get("aria-live"), "polite")
        self.assertEqual(status.text(), "")
        for path, document in self.documents.items():
            if path != "/kontakt":
                self.assertFalse(any("copy-email" in n.attrs.get("class", "").split() for n in document))

    def test_original_images_preserved_locally(self):
        for path, page in build.PAGES.items():
            sources = [n.attrs["src"] for n in self.documents[path] if n.tag == "img"]
            for event in page["events"]:
                if event["type"] != "image":
                    continue
                self.assertIn(event["src"], sources, path)
                relative = event["src"].lstrip("/")
                self.assertEqual(
                    hashlib.sha256((ROOT / relative).read_bytes()).digest(),
                    hashlib.sha256((build.OUTPUT / relative).read_bytes()).digest(),
                )

    def test_responsive_photos_keep_original_fallback_and_loading(self):
        for path, page in build.PAGES.items():
            images = [n for n in self.documents[path] if n.tag == "img" and n.within("main")]
            events = [event for event in page["events"] if event["type"] == "image"]
            self.assertEqual(len(images), len(events), path)
            for index, (node, event) in enumerate(zip(images, events)):
                with self.subTest(path=path, image=event["src"]):
                    self.assertEqual(node.attrs["src"], event["src"])
                    width, height = build.IMAGE_DIMENSIONS[event["src"]]
                    self.assertEqual((int(node.attrs["width"]), int(node.attrs["height"])), (width, height))
                    alt = event["alt"]
                    if alt.lower().endswith((".jpg", ".jpeg", ".png")):
                        alt = "Diana Juratovic im Studio" if "d256944" in event["src"] or "f1d8f5b" in event["src"] else "DJ Training Fitnessstudio"
                    self.assertEqual(node.attrs["alt"], alt)
                    eager = path != "/" or index == 0
                    self.assertEqual(node.attrs["loading"], "eager" if eager else "lazy")
                    self.assertEqual(node.attrs.get("fetchpriority"), "high" if eager else None)
                    self.assertEqual(node.attrs.get("decoding"), None if eager else "async")
                    self.assertEqual(node.parent.tag, "picture")
                    sources = [child for child in node.parent.children if getattr(child, "tag", None) == "source"]
                    self.assertEqual(len(sources), 1)
                    source = sources[0]
                    self.assertEqual(source.attrs["type"], "image/webp")
                    self.assertIn("(max-width: 760px)", source.attrs["sizes"])
                    candidates = source.attrs["srcset"].split(", ")
                    expected_widths = [w for w in (400, 600, 800, 1200, 1600) if w < width] + [width]
                    self.assertEqual(len(candidates), len(expected_widths))
                    for candidate, candidate_width in zip(candidates, expected_widths):
                        url, descriptor = candidate.split()
                        self.assertEqual(url, f'{event["src"][:-4]}-{candidate_width}.webp')
                        self.assertEqual(descriptor, f"{candidate_width}w")
                        original_file = ROOT / url.lstrip("/")
                        built_file = build.OUTPUT / url.lstrip("/")
                        self.assertEqual(webp_dimensions(original_file), (candidate_width, round(height * candidate_width / width)))
                        self.assertEqual(original_file.read_bytes(), built_file.read_bytes())

    def test_original_seo_preserved(self):
        for path, page in build.PAGES.items():
            output = self.documents[path]
            titles = title_surfaces(output)
            for key, actual in titles.items():
                expected = "Über mich | DJ Training" if path == "/ueber-mich" else page["meta"][key]
                with self.subTest(path=path, title=key):
                    self.assertEqual(actual, [expected])
            description = next(n.attrs["content"] for n in output if n.tag == "meta" and n.attrs.get("name") == "description")
            self.assertEqual(description, page["meta"].get("description", ""))
            canonical = next(n.attrs["href"] for n in output if n.tag == "link" and n.attrs.get("rel") == "canonical")
            self.assertEqual(canonical.rstrip("/"), page["meta"]["canonical"].rstrip("/"))
            for name in ("og:description", "og:type", "og:site_name", "twitter:card", "twitter:description", "fb:admins", "fb_admins_meta_tag", "facebook-domain-verification"):
                expected = page["meta"].get(name)
                if expected:
                    actual = next(n.attrs["content"] for n in output if n.tag == "meta" and (n.attrs.get("name") or n.attrs.get("property")) == name)
                    self.assertEqual(actual, expected)
            actual_image = next(n.attrs["content"] for n in output if n.tag == "meta" and n.attrs.get("property") == "og:image")
            original_media = unquote(page["meta"]["og:image"].split("/v1/")[0])
            self.assertEqual(actual_image, build.ORIGIN + build.SITE["images"][original_media])

    def test_about_original_titles_remain_in_capture_and_snapshot(self):
        page = build.PAGES["/ueber-mich"]
        for key in ("title", "og:title", "twitter:title"):
            self.assertEqual(page["meta"][key], "Book Online")
        snapshot = (ROOT / "source" / "ueber-mich.html").read_bytes()
        self.assertEqual(hashlib.sha256(snapshot).hexdigest(), page["sha256"])
        self.assertEqual(
            title_surfaces(nodes(snapshot.decode("utf-8"))),
            {key: ["Book Online"] for key in ("title", "og:title", "twitter:title")},
        )

    def test_existing_structured_data_and_icons_preserved(self):
        for path, page in build.PAGES.items():
            output = self.documents[path]
            schemas = [json.loads(n.text()) for n in output if n.tag == "script" and n.attrs.get("type") == "application/ld+json"]
            self.assertEqual(len(schemas), len(page["schemas"]))
            for original, actual in zip(page["schemas"], schemas):
                for key in original:
                    if key != "image":
                        self.assertEqual(actual[key], original[key])
                if "image" in original:
                    self.assertEqual(actual["image"], build.ORIGIN + build.SITE["images"][original["image"]])
            for icon in page["icons"]:
                self.assertTrue(any(n.tag == "link" and n.attrs.get("rel") == icon["rel"] and n.attrs.get("href") == icon["href"] for n in output))

    def test_all_internal_links_assets_and_fragments_resolve(self):
        for path, output in self.documents.items():
            for node in output:
                target = node.attrs.get("href") if node.tag in ("a", "link") else node.attrs.get("src") if node.tag in ("img", "script") else None
                if not target:
                    continue
                parts = urlsplit(target)
                if parts.scheme or parts.netloc:
                    continue
                local_path = unquote(parts.path) or path
                if local_path in build.PAGES:
                    destination_nodes = self.documents[local_path]
                    destination = output_path(local_path)
                elif local_path.rstrip("/") in build.PAGES:
                    destination_nodes = self.documents[local_path.rstrip("/")]
                    destination = output_path(local_path.rstrip("/"))
                else:
                    destination = build.OUTPUT / local_path.lstrip("/")
                    destination_nodes = []
                with self.subTest(page=path, target=target):
                    self.assertTrue(destination.is_file())
                    if parts.fragment:
                        self.assertIn(parts.fragment, [n.attrs.get("id") for n in destination_nodes])

    def test_no_wix_or_third_party_runtime_requests(self):
        for path, output in self.documents.items():
            for node in output:
                if node.tag in ("script", "img", "iframe", "link"):
                    resource = node.attrs.get("src", "")
                    if node.tag == "link" and node.attrs.get("rel") == "stylesheet":
                        resource = node.attrs.get("href", "")
                    with self.subTest(path=path, resource=resource):
                        self.assertFalse(urlsplit(resource).netloc)
                self.assertNotEqual(node.tag, "iframe")
                self.assertNotEqual(node.tag, "form")
                self.assertNotIn("onclick", node.attrs)

    def test_semantics_and_local_preview_indexing(self):
        for path, output in self.documents.items():
            with self.subTest(path=path):
                self.assertEqual(len([n for n in output if n.tag == "h1"]), 1)
                self.assertEqual(len([n for n in output if n.tag == "main"]), 1)
                ids = [n.attrs["id"] for n in output if "id" in n.attrs]
                self.assertEqual(len(ids), len(set(ids)))
                robots = next(n.attrs["content"] for n in output if n.tag == "meta" and n.attrs.get("name") == "robots")
                self.assertEqual(robots, "noindex,nofollow")
        self.assertIn("Disallow: /", (build.OUTPUT / "robots.txt").read_text())

    def test_sitemap_has_every_original_page(self):
        tree = ET.parse(build.OUTPUT / "sitemap.xml")
        locations = [n.text.rstrip("/") for n in tree.iter() if n.tag.endswith("}loc")]
        self.assertEqual(set(locations), {p["url"].rstrip("/") for p in build.PAGES.values()})

    def test_production_build_enables_indexing_and_sets_origin(self):
        try:
            build.build(production=True, origin="https://example.com")
            for path in build.PAGES:
                rendered = output_path(path).read_text(encoding="utf-8")
                self.assertIn('<meta name="robots" content="index,follow">', rendered)
                self.assertIn(f'<link rel="canonical" href="https://example.com{quote(path, safe="/")}">', rendered)
                self.assertNotIn("Nicht zur Veröffentlichung freigegeben", rendered)
                for key, actual in title_surfaces(nodes(rendered)).items():
                    expected = "Über mich | DJ Training" if path == "/ueber-mich" else build.PAGES[path]["meta"][key]
                    with self.subTest(path=path, title=key):
                        self.assertEqual(actual, [expected])
            self.assertIn("Allow: /", (build.OUTPUT / "robots.txt").read_text())
            error = (build.OUTPUT / "404.html").read_text(encoding="utf-8")
            self.assertIn('content="noindex,nofollow"', error)
            self.assertNotIn('rel="canonical"', error)
        finally:
            build.build()


if __name__ == "__main__":
    unittest.main()
