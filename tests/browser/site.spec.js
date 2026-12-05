const { test: base, expect } = require("@playwright/test");
const AxeBuilder = require("@axe-core/playwright").default;

const routes = [
  "/", "/angebot", "/personal-training", "/gruppentraining",
  "/ernährungscoaching", "/trainingszeiten", "/ueber-mich",
  "/kundenstimmen", "/kontakt", "/impressum", "/datenschutz", "/agbs",
];
const origin = "http://127.0.0.1:4173";

const test = base.extend({
  page: async ({ page }, use) => {
    const errors = [];
    page.on("pageerror", error => errors.push(`Page error: ${error.stack || error.message}`));
    page.on("response", response => {
      if (response.status() >= 400) errors.push(`HTTP ${response.status()}: ${response.url()}`);
    });
    await page.route("**/*", async route => {
      const url = route.request().url();
      if (new URL(url).origin !== origin) {
        errors.push(`Unexpected external request: ${url}`);
        await route.abort();
      } else {
        await route.continue();
      }
    });
    await use(page);
    expect(errors, "Unexpected browser errors or requests").toEqual([]);
  },
});

for (const width of [320, 390, 768, 1280]) {
  for (const theme of ["light", "dark"]) {
    for (const path of routes) {
      test(`${path} at ${width}px in ${theme}`, async ({ page }) => {
        await page.setViewportSize({ width, height: 900 });
        const response = await page.goto(`${path}?scoutTheme=${theme}`);
        expect(response.status()).toBe(200);
        await expect(page.locator("html")).toHaveAttribute("data-theme", theme);
        await expect(page.locator("main")).toBeVisible();

        const brokenImages = await page.locator("img").evaluateAll(async images => {
          return (await Promise.all(images.map(async image => {
            image.loading = "eager";
            try {
              await image.decode();
              return image.naturalWidth ? null : image.currentSrc;
            } catch {
              return image.currentSrc || image.src;
            }
          }))).filter(Boolean);
        });
        expect(brokenImages, "Images that failed to load or decode").toEqual([]);
        const dimensions = await page.evaluate(() => ({
          viewport: document.documentElement.clientWidth,
          scroll: document.documentElement.scrollWidth,
        }));
        expect(dimensions.scroll, JSON.stringify(dimensions)).toBeLessThanOrEqual(dimensions.viewport);
      });
    }
  }
}

test("mobile menu and nested services support keyboard and Escape focus return", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 900 });
  await page.goto("/");
  const menu = page.getByRole("button", { name: "Menü" });
  const navigation = page.getByRole("navigation", { name: "Hauptnavigation" });
  const services = navigation.locator("summary");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(menu).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await expect(navigation).toBeVisible();
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(services).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(navigation.locator("details")).toHaveAttribute("open", "");
  await expect(navigation.getByRole("link", { name: "Personal Training" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(navigation.locator("details")).not.toHaveAttribute("open");
  await expect(services).toBeFocused();
  await page.keyboard.press("Escape");
  await expect(menu).toHaveAttribute("aria-expanded", "false");
  await expect(navigation).toBeHidden();
  await expect(menu).toBeFocused();
  await page.keyboard.press("Space");
  await expect(menu).toHaveAttribute("aria-expanded", "true");
  await page.keyboard.press("Space");
  await expect(menu).toHaveAttribute("aria-expanded", "false");
});

test("desktop services dropdown supports keyboard navigation", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.goto("/");
  const services = page.locator(".nav-services");
  const summary = services.locator("summary");
  for (let i = 0; i < 5; i++) await page.keyboard.press("Tab");
  await expect(summary).toBeFocused();
  await page.keyboard.press("Space");
  await expect(services).toHaveAttribute("open", "");
  await page.keyboard.press("Escape");
  await expect(services).not.toHaveAttribute("open");
  await expect(summary).toBeFocused();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(services.getByRole("link", { name: "Gruppentraining" })).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/gruppentraining$/);
  await expect(page.locator("main")).toBeVisible();
});

test("HIIT jump reaches its section", async ({ page }) => {
  await page.goto("/personal-training");
  await page.locator('a[href="/personal-training#hiit"]').click();
  await expect(page).toHaveURL(/\/personal-training#hiit$/);
  await expect(page.locator("#hiit")).toBeInViewport();
});

test("Unicode direct entry, reload and browser history", async ({ page }) => {
  await page.goto("/ernährungscoaching");
  await expect(page).toHaveURL(/\/ern%C3%A4hrungscoaching$/i);
  await expect(page.locator("main")).toBeVisible();
  await page.reload();
  await expect(page.locator("main")).toBeVisible();
  await page.getByRole("navigation", { name: "Hauptnavigation" }).getByRole("link", { name: "Kontakt" }).click();
  await expect(page).toHaveURL(/\/kontakt$/);
  await page.goBack();
  await expect(page).toHaveURL(/\/ern%C3%A4hrungscoaching$/i);
  await page.goForward();
  await expect(page).toHaveURL(/\/kontakt$/);
});

for (const theme of ["light", "dark"]) {
  for (const path of ["/", "/personal-training", "/kontakt", "/datenschutz"]) {
    test(`accessibility ${path} in ${theme}`, async ({ page }) => {
      await page.goto(`${path}?scoutTheme=${theme}`);
      const results = await new AxeBuilder({ page }).analyze();
      expect(results.violations, JSON.stringify(results.violations, null, 2)).toEqual([]);
    });
  }
}
