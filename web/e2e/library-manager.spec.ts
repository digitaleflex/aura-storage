import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

/**
 * S04 — enhancements of "Ma bibliothèque". The stylesheet and both scripts
 * are the real portal assets; the rows are a minimal fixture built from the
 * same data-* contract as api/public_ui.py.
 */
const css = fileURLToPath(new URL("../../api/portal_assets/portal.css", import.meta.url));
const tabsScript = fileURLToPath(new URL("../../api/portal_assets/library-tabs.js", import.meta.url));
const managerScript = fileURLToPath(new URL("../../api/portal_assets/library-manager.js", import.meta.url));

const row = (
  slug: string,
  title: string,
  author: string,
  updated: number,
  progress: number,
  duration: number,
) =>
  `<li class="listen-item" data-library-item data-title="${title}" data-author="${author}" ` +
  `data-kind="${slug}" data-updated="${updated}" data-progress="${progress}" ` +
  `data-duration="${duration}" data-url="/livre/${title.toLowerCase()}">` +
  `<span class="listen-title">${title}</span></li>`;

const html = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Bibliothèque</title></head><body>
<main class="profile-shell"><div class="profile-layout"><div class="profile-content">
<section class="profile-card" id="bibliotheque"><h2>Ma bibliothèque</h2>
<div class="library-tabs" data-tabs>
  <div class="library-toolbar" role="search">
    <label class="library-search"><span class="sr-only">Rechercher dans ma bibliothèque</span><input id="library-search" type="search" placeholder="Rechercher un livre, un auteur…"></label>
    <div class="library-filters" role="group" aria-label="Filtrer par collection">
      <button type="button" class="library-filter" data-filter="all" aria-pressed="true">Tout</button>
      <button type="button" class="library-filter" data-filter="en-cours" aria-pressed="false">En cours</button>
      <button type="button" class="library-filter" data-filter="termines" aria-pressed="false">Terminés</button>
    </div>
    <label class="library-sort-label">Trier <select id="library-sort">
      <option value="recent">Activité récente</option><option value="title">Nom (A–Z)</option>
      <option value="progress">Progression</option><option value="duration">Durée</option>
    </select></label>
    <div class="library-views" role="group" aria-label="Mode d’affichage">
      <button type="button" class="view-toggle" data-view="list" aria-pressed="true">Liste</button>
      <button type="button" class="view-toggle" data-view="grid" aria-pressed="false">Grille</button>
    </div>
  </div>
  <p class="library-result-count" role="status" aria-live="polite"></p>
  <p class="library-no-results" hidden>Aucun élément ne correspond à votre recherche.</p>
  <div class="tablist" role="tablist" aria-label="Ma bibliothèque">
    <a class="tab" role="tab" id="tab-en-cours" href="#panel-en-cours" aria-controls="panel-en-cours" aria-selected="true" tabindex="0">En cours</a>
    <a class="tab" role="tab" id="tab-termines" href="#panel-termines" aria-controls="panel-termines" aria-selected="false" tabindex="-1">Terminés</a>
  </div>
  <section class="tab-panel" id="panel-en-cours" role="tabpanel" aria-labelledby="tab-en-cours" tabindex="0">
    <ul class="listen-list">${row("en-cours", "Alpha", "Auteur A", 300, 30, 3600)}${row("en-cours", "Beta", "Auteur B", 100, 80, 7200)}</ul>
  </section>
  <section class="tab-panel" id="panel-termines" role="tabpanel" aria-labelledby="tab-termines" tabindex="0" hidden>
    <ul class="listen-list">${row("termines", "Gamma", "Auteur C", 200, 100, 1800)}</ul>
  </section>
  <dialog id="library-detail" aria-labelledby="library-detail-title">
    <h3 id="library-detail-title"></h3><p class="library-detail-meta"></p>
    <div class="library-detail-progress" hidden><div class="resume-progress"><span></span></div><p class="fine"></p></div>
    <div class="dialog-actions"><a class="primary-button" id="library-detail-open" href="#">Ouvrir la fiche</a><button type="button" class="button-secondary" data-close-detail>Fermer</button></div>
  </dialog>
</div></section></div></div></main></body></html>`;

async function open(page: import("@playwright/test").Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.hostname === "bibliotheque.test") {
      return route.fulfill({ status: 200, contentType: "text/html", body: html });
    }
    return route.abort();
  });
  await page.goto("http://bibliotheque.test/profil");
  await page.addStyleTag({ path: css });
  await page.addScriptTag({ path: tabsScript });
  await page.addScriptTag({ path: managerScript });
}

test("search filters the real rows and reports the result count", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  await page.locator("#library-search").fill("Beta");
  await expect(page.locator('[data-library-item][data-title="Beta"]')).toBeVisible();
  await expect(page.locator('[data-library-item][data-title="Alpha"]')).toBeHidden();
  await expect(page.locator(".library-result-count")).toHaveText("1 résultat");

  await page.locator("#library-search").fill("introuvable");
  await expect(page.locator(".library-no-results")).toBeVisible();
  await expect(page.locator(".library-result-count")).toHaveText("0 résultat");
});

test("sorting and view toggle work on the rendered rows", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  await expect(page.locator("#panel-en-cours [data-library-item]").first()).toHaveAttribute("data-title", "Alpha");
  await page.locator("#library-sort").selectOption("title");
  await expect(page.locator("#panel-en-cours [data-library-item]").first()).toHaveAttribute("data-title", "Alpha");
  await page.locator("#library-sort").selectOption("progress");
  await expect(page.locator("#panel-en-cours [data-library-item]").first()).toHaveAttribute("data-title", "Beta");

  await page.locator('[data-view="grid"]').click();
  await expect(page.locator("[data-tabs]")).toHaveClass(/view-grid/);
  await expect(page.locator('[data-view="grid"]')).toHaveAttribute("aria-pressed", "true");
});

test("a collection filter activates the matching tab", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  await page.locator('[data-filter="termines"]').click();
  await expect(page.locator("#tab-termines")).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("#panel-termines")).toBeVisible();
  await expect(page.locator('[data-filter="termines"]')).toHaveAttribute("aria-pressed", "true");
});

test("the details dialog shows only data carried by the row", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  await page.locator('[data-title="Beta"] [data-detail]').click();
  await expect(page.locator("#library-detail")).toBeVisible();
  await expect(page.locator("#library-detail-title")).toHaveText("Beta");
  await expect(page.locator(".library-detail-meta")).toContainText("Auteur B");
  await expect(page.locator("#library-detail-open")).toHaveAttribute("href", "/livre/beta");
  await expect(page.locator(".library-detail-progress")).toBeVisible();
  await page.locator("[data-close-detail]").click();
  await expect(page.locator("#library-detail")).toBeHidden();
});

test("mobile: the toolbar has no horizontal overflow", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);

  await expect(page.locator("#library-search")).toBeVisible();
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
