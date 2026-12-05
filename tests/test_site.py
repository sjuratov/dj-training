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

    def test_original_seo_preserved(self):
        for path, page in build.PAGES.items():
            output = self.documents[path]
            self.assertEqual(next(n.text() for n in output if n.tag == "title"), page["meta"]["title"])
            description = next(n.attrs["content"] for n in output if n.tag == "meta" and n.attrs.get("name") == "description")
            self.assertEqual(description, page["meta"].get("description", ""))
            canonical = next(n.attrs["href"] for n in output if n.tag == "link" and n.attrs.get("rel") == "canonical")
            self.assertEqual(canonical.rstrip("/"), page["meta"]["canonical"].rstrip("/"))
            for name in ("og:title", "og:description", "og:type", "og:site_name", "twitter:card", "twitter:title", "twitter:description", "fb:admins", "fb_admins_meta_tag", "facebook-domain-verification"):
                expected = page["meta"].get(name)
                if expected:
                    actual = next(n.attrs["content"] for n in output if n.tag == "meta" and (n.attrs.get("name") or n.attrs.get("property")) == name)
                    self.assertEqual(actual, expected)
            actual_image = next(n.attrs["content"] for n in output if n.tag == "meta" and n.attrs.get("property") == "og:image")
            original_media = unquote(page["meta"]["og:image"].split("/v1/")[0])
            self.assertEqual(actual_image, build.ORIGIN + build.SITE["images"][original_media])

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
            self.assertIn("Allow: /", (build.OUTPUT / "robots.txt").read_text())
            error = (build.OUTPUT / "404.html").read_text(encoding="utf-8")
            self.assertIn('content="noindex,nofollow"', error)
            self.assertNotIn('rel="canonical"', error)
        finally:
            build.build()


if __name__ == "__main__":
    unittest.main()
