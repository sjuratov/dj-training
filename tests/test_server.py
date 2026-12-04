import sys
import threading
import unittest
import urllib.error
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from build import OUTPUT, build
from serve import Handler


class QuietHandler(Handler):
    def log_message(self, format, *args):
        pass


class PreviewServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        build()
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(OUTPUT)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.origin = "http://127.0.0.1:" + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()

    def test_extensionless_and_unicode_deep_links_do_not_redirect(self):
        for path in ("/personal-training", "/ern%C3%A4hrungscoaching", "/kontakt?scoutTheme=dark"):
            with self.subTest(path=path):
                with urllib.request.urlopen(self.origin + path, timeout=5) as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(response.url, self.origin + path)
                    self.assertIn("noindex", response.headers["X-Robots-Tag"])
                    self.assertIn(b'<main id="inhalt"', response.read())

    def test_unknown_pages_and_source_files_return_a_real_404(self):
        for path in ("/does-not-exist", "/source/site.json", "/../source/site.json"):
            with self.subTest(path=path):
                with self.assertRaises(urllib.error.HTTPError) as error:
                    urllib.request.urlopen(self.origin + path, timeout=5)
                self.assertEqual(error.exception.code, 404)
                self.assertIn("Seite nicht gefunden.", error.exception.read().decode("utf-8"))
                error.exception.close()

    def test_static_assets_have_correct_content_type_and_noindex(self):
        request = urllib.request.Request(self.origin + "/assets/site.css", method="HEAD")
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("text/css", response.headers["Content-Type"])
            self.assertIn("noindex", response.headers["X-Robots-Tag"])
            self.assertEqual(response.read(), b"")


if __name__ == "__main__":
    unittest.main()
