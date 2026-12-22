import { expect, test } from "@playwright/test";
import { AxeBuilder } from "@axe-core/playwright";
import { fileURLToPath } from "node:url";

/**
 * Recette #448 — accessibilité (axe) de la page Mon écoute aux largeurs
 * desktop (1440 px) et mobile (390 px). Le balisage reflète api/public_ui.py.
 */
const css = fileURLToPath(new URL("../../api/portal_assets/portal.css", import.meta.url));

const pageHtml = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head><body>
<a class="skip-link" href="#main">Aller au contenu</a>
<main class="profile-shell listen-space" id="main">
  <nav class="profile-sidebar" aria-label="Sections de Mon écoute"><a href="#reprendre">Reprendre</a></nav>
  <div class="profile-content"><section id="reprendre"><h2>Reprendre</h2></section></div>
</main>
</body></html>`;

async function open(page: import("@playwright/test").Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.hostname === "profil.test" && url.pathname === "/profil") {
      return route.fulfill({ status: 200, contentType: "text/html", body: pageHtml });
    }
    return route.abort();
  });
  await page.goto("http://profil.test/profil");
  await page.addStyleTag({ path: css });
}

test.describe("Mon écoute — accessibilité", () => {
  test.beforeEach(async ({ page }) => {
    await page.emulateMedia({ reducedMotion: "reduce" });
  });

  for (const width of [1440, 390]) {
    test(`aucune violation sérieuse à ${width}px`, async ({ page }) => {
      await page.setViewportSize({ width, height: 900 });
      await open(page);
      const results = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa"])
        .analyze();
      expect(results.violations.filter((v) => v.impact === "critical" || v.impact === "serious")).toEqual([]);
    });
  }
});
