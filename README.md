# DJ Training — local static rebuild

## Start

Requires Python 3.10 or later. No pip/npm packages, accounts or Wix subscription are needed to run the captured site.

From this directory:

```sh
python3 serve.py
```

Then open <http://127.0.0.1:4173>.

On this Mac you can also double-click `start.command`, then open the same URL. If macOS asks about a downloaded file, review it through the normal OS prompt; do not disable system security. The Terminal window keeps the server running.

Stop with Ctrl+C. To use another port:

```sh
python3 serve.py --port 4174
```

The server listens only on this computer's loopback interface. Do not double-click `index.html`: root-relative navigation expects an HTTP server. Restart the server after changing source content, templates or CSS/JavaScript so that `public/` is rebuilt. The site itself has no runtime network dependency.

## Layout

```text
public/              Generated static website; the only deployable directory
assets/              Shared CSS, navigation JS, original images and prepared photo variants
source/site.json     Original content blocks, links, metadata and image map
source/*.html        Unmodified original public Wix HTML, for comparison only
scripts/capture.py   Optional owner-authorized recapture tool; requires internet
scripts/prepare_images.py  Optional local photo-variant preparation tool
build.py             Builds all 12 routes without third-party dependencies
serve.py             Builds and serves a local-only, non-indexable preview
tests/               Content, SEO, image, link and build-mode regression tests
```

Do not deploy the source HTML snapshots, scripts or project directory. The source snapshots contain Wix's runtime; the generated public site does not. Do not rerun `capture.py` unless you intentionally want to replace the baseline with the current live site's content.

### Referencing captured blocks

Find a page by `path` in `source/site.json`, then inspect its `events` and the corresponding `source/*.html` snapshot to identify the intended block. `build.py`'s `REFERENCES` maps descriptive page-specific names to captured text IDs, image paths, or link labels and destinations. Use the name in the renderer; do not rely on event positions. Each reference must resolve uniquely, or the build reports the page and block. The three identical Personal Training jump links have no individual captured identifiers: their shared reference requires exactly three identical records.

After an owner-authorized recapture, review the snapshot and content changes, then update any affected references to the intended captured fields. Never change captured content merely to satisfy a reference. Check for missing or ambiguous blocks, run the tests, and compare clean preview and production output against the previous build; review any intentional content differences separately.

## Design and content contract

The existing 12 addressable pages are retained rather than merged into a single-page app. Direct entry, reload and browser Back/Forward use normal links. The six original navigation labels remain, with explicit service links under Angebot. On narrow screens the menu is a button with an expanded state, Escape closes menus and returns focus, and navigation remains available without JS.

The design uses original monochrome photography, warm light surfaces, a rose accent, responsive system typography and a readable prose column. The same semantic color tokens support the operating system's dark preference. Override in a preview with `?scoutTheme=light` or `?scoutTheme=dark`. No external fonts, analytics, embeds, cookies, browser storage or remote assets are used. The original oversized quote treatment is presented as plain typography rather than a colored side-tab/card border.

All captured editorial text, prices, terms, testimonials and photographs are preserved. Whitespace-only paragraphs, inline Wix styles and Wix runtime are removed. Image filenames are replaced with descriptive alt text where needed. Existing image alt text that was meaningful is retained.

**Intentional functional changes:**

- The contact form and its field labels are replaced by mailto/tel links. The contact page also offers a copy-email button when JavaScript is available, with manual copy instructions if clipboard access fails. No message is sent by the website.
- The live feedback/comments widget becomes a feedback email link. Published testimonials remain in full. No moderation or comment database is bundled; dashboard-only data and live widget comments were not exported.
- Wix chat is not reproduced.
- The three Personal Training jump links now target the relevant sections.
- No maps or social widgets load automatically; external profile/source links remain normal outbound links.

The original page titles and descriptions are deliberately retained, with one approved exception: `/ueber-mich` uses `Über mich | DJ Training` for the document, Open Graph and Twitter titles instead of the captured `Book Online`. The original metadata and HTML snapshot remain unchanged as provenance. No marketing, medical claims, pricing, schedules or testimonials have been rewritten. Metadata social preview images now point to the matching locally hosted photos.

## Verification

GitHub Actions runs the content, preview-server, and copy-email regression tests, a normal
static preview build, and a JavaScript syntax check on pull requests and pushes
to `main`. The checks use Python 3.10 (the minimum supported version) and
Python 3.15 (the current stable version), with Node.js available on the runner.
To run the same checks locally, install Python 3.10 or later and Node.js, then:

```sh
python3 -m unittest discover -s tests -v
node --test tests/test_copy_email.js
python3 build.py
node --check assets/site.js
```

The JavaScript test requires Node.js. Content checks compare each source block with its corresponding rendered `data-source-id`. They cover complete body text (except the explicitly replaced form heading), footer text, original calls to action, every original photo, metadata, internal links/assets/fragments, sitemap and indexing modes. Original social-preview text (apart from the approved About title), domain-verification tags, favicon/logo and LocalBusiness/WebSite structured data are also retained.

### Outbound link review

The generated site has seven distinct HTTP(S) anchor destinations: the Facebook, Google and Wix privacy policies; the DJ Training Facebook and Instagram profiles; Adobe Stock; and Canva. The twelve `dj-training.com` canonical URLs are metadata, not outbound anchors. The captured source and HTML snapshots remain unchanged. `HREF_OVERRIDES` in `build.py` applies only these four corrections to identified source blocks:

- The Facebook and Wix privacy hrefs lose the trailing period; Google uses its [German privacy policy](https://policies.google.com/privacy?hl=de) over HTTPS. The visible URLs and legal text remain unchanged.
- The testimonial's Facebook notifications/activity URL becomes the same [public DJ Training page](https://www.facebook.com/DJTrainingFitnessStudioJuratovic/) already used in the footer, without notification or tracking parameters.

On 2026-12-05, browser checks returned 404 for the three original dotted privacy URLs and 200 for the corrected policies. The Facebook page returned 200 and identified the studio; the original notification URL redirected to that page rather than the testimonial. The twelve live canonical routes returned 200. Instagram redirected to login and then returned 429, while Adobe Stock and Canva returned 403 verification challenges; their accessibility beyond those restrictions remains unverified. Such responses alone do not prove a link is broken. Shell requests were blocked by DNS in the checking environment.

The rebuilt social-preview and structured-data image URLs returned 404 on the current live Wix site; those images exist in `public/`, so the live response does not establish their status after deployment.

### Browser checks

For the dev-only Chromium suite, install Node.js 22.12 or newer and run:

```sh
npm ci
npx playwright install chromium
npm run test:browser
```

On Linux, Playwright may also require system libraries; use `npx playwright install --with-deps chromium` if needed. The runner builds and starts `serve.py` on `127.0.0.1:4173`, waits for it, and stops it afterward; stop any existing server on that port first. It blocks and reports external runtime requests and never sends email. Dependencies are not included in `public/`.

The suite checks all 12 routes at four widths and in both themes for overflow, image decoding, page errors and unexpected requests, plus targeted keyboard, anchor and browser-history interactions. Axe checks representative home, service, contact and legal pages in both themes. Automated accessibility checks are not a complete accessibility certification.

The separate **Browser checks** GitHub Actions workflow runs on pull requests, pushes to `main`, and manual dispatch. Failed tests save screenshots and traces in `test-results/`; CI uploads these as the `browser-test-results` artifact. Open a trace locally with `npx playwright show-trace path/to/trace.zip`. Test names and failure messages identify the route, width, theme or interaction.

Still review visually at mobile and desktop sizes, test with screen readers and real devices, check focus order and usability, and test Safari/Firefox, printing, offline behavior and actual hosting separately. Verify email destinations without sending a message unless explicitly authorized.

**Manual visitor tasks:**

1. Home → Personal Training → HIIT section → find the full original prices.
2. Angebot → Gruppentraining → find schedule and email trial request.
3. Open `/ernährungscoaching` directly, reload, navigate, and use Back/Forward.
4. Kontakt → inspect the visible address and mailto destination; no submission.
5. Narrow screen → open menu and Angebot, navigate, close with Escape; read all prices and testimonials without horizontal page scrolling.

**Observed on this Mac in Chromium:**

- All 12 pages rendered at 320, 390, 768 and 1280 pixel frame widths in both light and dark themes (96 combinations), with no measured horizontal page overflow, failed image decodes or third-party resource requests.
- Computed text contrast checks at those sizes/themes found no failures under the checks used. This is not a full WCAG conformance assessment.
- Desktop keyboard Enter/Escape navigation, service dropdown navigation, HIIT section jump, full pricing, group schedule and email destination, direct Unicode URL, reload and browser Back/Forward were exercised.
- Mobile menu expanded state and Escape focus return were exercised.
- Homepage and mobile pricing screenshots were visually inspected.
- No email was sent. Screen readers, Safari/Firefox, actual printing, offline network disconnection and production hosting/DNS were not tested.

## Before any public launch

The website is still a local preview; the GitHub repository is public, but the website has not been deployed. No DNS, mail, registrar, Wix billing or hosting account was changed.

The local build includes `noindex,nofollow` and a `robots.txt` blocking crawling. The local server always adds `X-Robots-Tag: noindex, nofollow`. These are indexing hints, not access protection. Keep previews private.

**The privacy statement must be reviewed before publication.** It is reproduced verbatim because the final host is not selected. It still names Wix and describes a contact form, newsletter and Google Maps. It is not accurate for the rebuilt site's processing and must be reviewed and approved before publication. Update it for the actual host, server logs, email provider, external links, retention, transfers and any added services. No replacement legal assurances have been invented.

Also review:

- Whether permissions cover rehosting all licensed images and published testimonials. Original files are included; do not assume public-domain rights.
- Existing typos and old testimonial references to training schedules. Any further copy/SEO correction needs explicit content approval.
- Archive any Wix contacts, submissions or live comments needed by the business; those private records are not part of this public crawl.
- Keep `www.dj-training.com` as the canonical host unless intentionally changing. Preserve all 12 paths, including `/ernährungscoaching`. Static hosts may normalize a path to a trailing slash; configure permanent redirects/canonical rules once a host is selected. Do not lose the old non-slash entry URLs.
- Preserve MX, SPF, DKIM, DMARC and verification DNS records. Moving web hosting must not cancel domain registration or email service.
- Configure apex/www redirects, HTTPS, a real HTTP 404 response, server headers and any host-specific routing after choosing the provider.
- GitHub Pages commercial-use policy remains a separate hosting decision; rebuilding statically does not remove that restriction.
- Test forms/email actions, mobile layout, images, redirects, SEO metadata, mail delivery and DNS before cancelling any Wix plan.

Only after that review, generate a publishable build:

```sh
python3 build.py --production
```

Or, if the final canonical host is different:

```sh
python3 build.py --production --origin https://www.example.com
```

Upload only `public/`. The production switch enables indexing and removes the preview note; it does not certify legal readiness or configure a hosting service. Running `serve.py` or the tests restores the safe local-preview build.

## Asset and content provenance

The baseline is the owner's public [dj-training.com](https://www.dj-training.com/) site. `source/site.json` records capture time, original URLs and original page hashes. Original JPEG photographs and social PNG icons were downloaded from the original Wix media URLs; the original favicon/logo is included as well. Served website assets are now entirely local. Existing LocalBusiness and WebSite structured data are retained, with the business image relocated to a local asset.

The committed WebP variants are resized from the original JPEGs without cropping or upscaling, retain embedded color profiles, and are selected locally with `picture`/`srcset`. The original JPEG remains the fallback and the source for metadata. If an approved original photo changes, regenerate the variants and commit them alongside it:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-images.txt
.venv/bin/python scripts/prepare_images.py
```

The preparation dependency is only needed for this maintenance step, not for `build.py`, the preview server or the tests. Pillow 13.0.0 with libwebp 1.6.0 was used for the committed files; different libwebp versions can produce different bytes. Review the rendered images and remove obsolete variants if original files or candidate widths change. Keep the responsive `sizes` in `build.py` in sync with the image layouts in `assets/site.css`.
