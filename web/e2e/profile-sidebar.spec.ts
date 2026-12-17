import { expect, test } from "@playwright/test";
import { AxeBuilder } from "@axe-core/playwright";
import { fileURLToPath } from "node:url";

/**
 * Browser-level coverage of the "Mon écoute" navigation. The markup mirrors
 * api/public_ui.py; the real stylesheet and scripts are loaded from
 * api/portal_assets so layout and behaviour are tested, not a mock.
 */
const css = fileURLToPath(new URL("../../api/portal_assets/portal.css", import.meta.url));
const tabsScript = fileURLToPath(new URL("../../api/portal_assets/library-tabs.js", import.meta.url));
const navScript = fileURLToPath(new URL("../../api/portal_assets/profile-nav.js", import.meta.url));

const tabs = [
  ["en-cours", "En cours", "2"],
  ["termines", "Terminés", "1"],
  ["favoris", "Favoris", "0"],
  ["marque-pages", "Marque-pages", "3"],
  ["listes", "Listes", "1"],
] as const;

const sections = ["reprendre", "compte", "stats", "bibliotheque", "supprimer"] as const;
const labels: Record<string, string> = {
  reprendre: "Reprendre",
  compte: "Mon compte",
  stats: "Mes chiffres",
  bibliotheque: "Ma bibliothèque",
  supprimer: "Supprimer mon compte",
};
const bottomItems = [
  ["reprendre", "Reprendre"],
  ["bibliotheque", "Livres"],
  ["stats", "Chiffres"],
  ["compte", "Compte"],
] as const;

const logoutForm = (modifier: string) =>
  `<form class="profile-logout${modifier}" method="post" action="/api/public/logout">` +
  `<input type="hidden" name="csrf_token" value="tok">` +
  `<button class="profile-logout-button" type="submit">${sidebarIcon}` +
  `<span class="profile-sidebar-text">Déconnexion</span></button></form>`;

const svgIcon = '<svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/></svg>';
const sidebarIcon = `<span class="profile-sidebar-icon">${svgIcon}</span>`;
const bottomIcon = `<span class="profile-bottom-icon">${svgIcon}</span>`;

const sectionAnchor = (id: string) =>
  `<a class="profile-sidebar-link${id === "supprimer" ? " profile-sidebar-link-danger" : ""}" ` +
  `data-section="${id}" href="#${id}">${sidebarIcon}` +
  `<span class="profile-sidebar-text">${labels[id]}</span></a>`;

const sidebarTabLinks = tabs
  .map(
    ([slug, label, count]) =>
      `<li><a class="profile-sidebar-link profile-sidebar-link-sub" data-panel ` +
      `href="#panel-${slug}"><span class="profile-sidebar-text">${label}</span>` +
      `<span class="profile-sidebar-count">${count}</span></a></li>`,
  )
  .join("\n");

const sheetTabLinks = tabs
  .map(
    ([slug, label, count]) =>
      `<li><a class="profile-more-link" data-panel href="#panel-${slug}">` +
      `<span>${label}</span><span class="profile-sidebar-count">${count}</span></a></li>`,
  )
  .join("\n");

const sidebarLinks = [
  ...sections.slice(0, 3).map((id) => `<li>${sectionAnchor(id)}</li>`),
  `<li>${sectionAnchor("bibliotheque")}<ul class="profile-sidebar-sub" aria-label="Onglets de Ma bibliothèque">${sidebarTabLinks}</ul></li>`,
  `<li>${sectionAnchor("supprimer")}</li>`,
].join("\n");

const bottombarHtml = `<nav class="profile-bottombar" aria-label="Navigation de Mon écoute">
  ${bottomItems
    .map(
      ([id, label]) =>
        `<a class="profile-bottom-link" data-section="${id}" href="#${id}">${bottomIcon}` +
        `<span class="profile-bottom-text">${label}</span></a>`,
    )
    .join("\n")}
  <details class="profile-more">
    <summary aria-label="Plus de raccourcis">${bottomIcon}<span class="profile-bottom-text">Plus</span></summary>
    <div class="profile-more-backdrop" aria-hidden="true"></div>
    <div class="profile-more-sheet">
      <p class="profile-more-title">Onglets de Ma bibliothèque</p>
      <ul class="profile-more-list">${sheetTabLinks}</ul>
      <p class="profile-more-title">Le portail</p>
      <div class="profile-more-links"><a href="/">Accueil</a><a href="/#decouvrir">Découvrir</a><a href="/bibliotheque">La bibliothèque</a></div>
      <p class="profile-more-title">Mon compte</p>
      <div class="profile-more-links"><a class="profile-more-danger" href="#supprimer">Supprimer mon compte</a></div>
      ${logoutForm(" profile-logout-sheet")}
    </div>
  </details>
</nav>`;

const tabList = tabs
  .map(
    ([slug, label, count], index) =>
      `<a class="tab" role="tab" id="tab-${slug}" href="#panel-${slug}" ` +
      `aria-controls="panel-${slug}" aria-selected="${index === 0}" tabindex="${index === 0 ? 0 : -1}" ` +
      `aria-label="${label}, ${count}">${label} <span class="tab-count">${count}</span></a>`,
  )
  .join("\n");

const panels = tabs
  .map(
    ([slug, label]) =>
      `<section class="tab-panel" id="panel-${slug}" role="tabpanel" aria-labelledby="tab-${slug}" tabindex="0">` +
      `<h3 class="listen-subtitle">${label}</h3><div style="height:35vh"></div></section>`,
  )
  .join("\n");

const spacer = '<div style="height:55vh"></div>';

// Mirrors the real profile resume card: two designs share .resume-* classes.
const resumeCard = `<section class="profile-card profile-resume" id="reprendre" aria-labelledby="resume-title">
  <p class="section-tag">REPRENDRE L'ÉCOUTE</p>
  <div class="resume-layout">
    <div class="resume-cover resume-cover-fallback" aria-hidden="true"></div>
    <div class="resume-main">
      <h2 id="resume-title">Le Comte de Monte-Cristo</h2>
      <p class="fine">Alexandre Dumas</p>
      <div class="resume-progress" role="progressbar" aria-label="Progression" aria-valuemin="0" aria-valuemax="100" aria-valuenow="12"><span style="width:12%"></span></div>
      <p class="fine">12 % écoutés</p>
      <div class="resume-actions"><a class="primary-button" href="/">▶ Reprendre</a><a class="button-secondary" href="#bibliotheque">Voir mes 2 livres en cours</a></div>
    </div>
  </div></section>`;

const pageHtml = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Mon écoute — AURA</title></head><body>
<a class="skip-link" href="#main">Aller au contenu</a>
<header class="topbar"><a class="brand" href="/"><span class="word">aura</span></a></header>
<main class="profile-shell listen-space" id="main">
  <div class="profile-layout">
    <nav class="profile-sidebar" aria-label="Sections de Mon écoute">
      <a class="profile-sidebar-back" href="/">${sidebarIcon}<span class="profile-sidebar-text">Retour à la bibliothèque</span></a>
      <p class="profile-sidebar-label">Sections</p>
      <ul class="profile-sidebar-list">${sidebarLinks}</ul>
      ${logoutForm(" profile-logout-sidebar")}
    </nav>
    <div class="profile-content">
      <a class="back-link" href="/">← Retour à la bibliothèque</a>
      <header class="library-header profile-head listen-head"><p class="section-tag">MON ÉCOUTE</p><h1>Bonjour, Camille</h1></header>
      ${sections
        .map((id) =>
          id === "reprendre"
            ? resumeCard + spacer
            : id === "bibliotheque"
              ? `<section class="profile-card" id="bibliotheque"><h2>Ma bibliothèque</h2>
                 <div class="library-tabs" data-tabs><div class="tablist" role="tablist" aria-label="Ma bibliothèque">${tabList}</div>${panels}</div></section>`
              : `<section class="profile-card${id === "supprimer" ? " danger-card" : ""}" id="${id}"><h2>${labels[id]}</h2>${spacer}</section>`,
        )
        .join("\n")}
    </div>
  </div>
  ${bottombarHtml}
</main>
</body></html>`;

// Le hero « Reprendre » de l'accueil / du catalogue partage les classes
// .resume-* avec la carte du profil : il a son propre scope .home-resume.
const homeHtml = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>AURA — Accueil</title></head><body>
<a class="skip-link" href="#main">Aller au contenu</a>
<header class="topbar"><a class="brand" href="/"><span class="word">aura</span></a></header>
<main class="library" id="main">
  <section class="resume-card home-resume" id="resume-card" aria-label="Reprendre l'écoute">
    <div class="resume-cover" aria-hidden="true"></div>
    <div class="resume-copy"><p class="eyebrow">Reprendre l'écoute</p><h1>Le Comte de Monte-Cristo</h1>
      <p>Alexandre Dumas</p><p class="resume-meta">Arrêté à 1:10:10</p>
      <div class="resume-progress"><i style="width:12%"></i></div></div>
    <div class="resume-actions"><button type="button" class="primary-button">Continuer</button>
      <a class="secondary-link" href="/profil">2 autres livres en cours</a></div>
  </section>
</main>
</body></html>`;

async function openHome(page: import("@playwright/test").Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.hostname === "profil.test" && url.pathname === "/") {
      return route.fulfill({ status: 200, contentType: "text/html", body: homeHtml });
    }
    return route.abort();
  });
  await page.goto("http://profil.test/");
  await page.addStyleTag({ path: css });
}

async function open(page: import("@playwright/test").Page, hash = "") {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.hostname === "profil.test" && url.pathname === "/profil") {
      return route.fulfill({ status: 200, contentType: "text/html", body: pageHtml });
    }
    return route.abort();
  });
  await page.goto(`http://profil.test/profil${hash}`);
  await page.addStyleTag({ path: css });
  await page.addScriptTag({ path: tabsScript });
  await page.addScriptTag({ path: navScript });
}

test("desktop: the sidebar is a sticky column to the left of the content", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  const sidebar = page.locator(".profile-sidebar");
  const content = page.locator(".profile-content");
  await expect(sidebar).toBeVisible();
  await expect(page.locator(".profile-bottombar")).toBeHidden();
  const nav = (await sidebar.boundingBox())!;
  const main = (await content.boundingBox())!;
  expect(nav.x + nav.width).toBeLessThanOrEqual(main.x);
  expect(nav.y).toBeGreaterThan(60);

  await page.evaluate(() => window.scrollTo(0, 700));
  await expect.poll(async () => (await sidebar.boundingBox())!.y).toBeLessThan(200);
  await expect(content).toBeVisible();
});

test("the active link follows the section and stays unique", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  await page.locator('.profile-sidebar a[href="#stats"]').click();
  await expect(page.locator('.profile-sidebar a[href="#stats"]')).toHaveAttribute("aria-current", "location");
  await expect(page.locator(".profile-sidebar a[data-section][aria-current]")).toHaveCount(1);
  expect(new URL(page.url()).hash).toBe("#stats");
});

test("sidebar tab links activate the matching library panel", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  await page.locator('.profile-sidebar a[href="#panel-favoris"]').click();
  await expect(page.locator("#tab-favoris")).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("#panel-favoris")).toBeVisible();
  await expect(page.locator("#panel-en-cours")).toBeHidden();
  await expect(page.locator('.profile-sidebar a[href="#panel-favoris"]')).toHaveAttribute(
    "aria-current",
    "location",
  );
});

test("a deep link to a panel selects its tab on load", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page, "#panel-termines");

  await expect(page.locator("#tab-termines")).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("#panel-termines")).toBeVisible();
  await expect(page.locator('.profile-sidebar a[href="#bibliotheque"]')).toHaveAttribute(
    "aria-current",
    "location",
  );
  await expect(page.locator('.profile-sidebar a[href="#panel-termines"]')).toHaveAttribute(
    "aria-current",
    "location",
  );
});

test("mobile: a dedicated bottom bar replaces the desktop sidebar", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await open(page);

  await expect(page.locator(".profile-sidebar")).toBeHidden();
  const bar = page.locator(".profile-bottombar");
  await expect(bar).toBeVisible();
  const box = (await bar.boundingBox())!;
  expect(box.y + box.height).toBeGreaterThan(750);
  await expect(bar.locator("a[data-section]")).toHaveCount(4);
  await expect(bar.locator(':scope > a[href="#supprimer"]')).toHaveCount(0);
  await expect(page.locator(".profile-more")).toBeVisible();

  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  );
  expect(overflow).toBeLessThanOrEqual(1);
});

test("mobile: the Plus sheet exposes library shortcuts and closes after use", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await open(page);

  const more = page.locator(".profile-more");
  await expect(more.locator(".profile-more-sheet")).toBeHidden();
  await more.locator("summary").click();
  await expect(more.locator(".profile-more-sheet")).toBeVisible();
  await expect(more.locator(".profile-more-link")).toHaveCount(5);

  await more.locator('.profile-more-link[href="#panel-favoris"]').click();
  await expect(more.locator(".profile-more-sheet")).toBeHidden();
  await expect(page.locator("#tab-favoris")).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("#panel-favoris")).toBeVisible();
});

test("sign-out is reachable from the sidebar and from the Plus sheet", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);
  const sidebarLogout = page.locator('.profile-sidebar form[action="/api/public/logout"]');
  await expect(sidebarLogout).toBeVisible();
  await expect(sidebarLogout.locator('input[name="csrf_token"]')).toHaveAttribute("value", "tok");
  await expect(page.locator(".profile-sidebar .profile-sidebar-back")).toHaveAttribute("href", "/");

  await page.setViewportSize({ width: 390, height: 800 });
  await open(page);
  await page.locator(".profile-more summary").click();
  const sheetLogout = page.locator('.profile-more-sheet form[action="/api/public/logout"]');
  await expect(sheetLogout).toBeVisible();
  await expect(page.locator('.profile-more-sheet a[href="#supprimer"]')).toBeVisible();
  for (const href of ["/", "/#decouvrir", "/bibliotheque"]) {
    await expect(page.locator(`.profile-more-sheet a[href="${href}"]`)).toBeVisible();
  }
});

test("mobile: the bottom bar highlights the current section", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await open(page);

  await page.locator('.profile-bottombar a[href="#compte"]').click();
  await expect(page.locator('.profile-bottombar a[href="#compte"]')).toHaveAttribute(
    "aria-current",
    "location",
  );
  await expect(page.locator(".profile-bottombar a[data-section][aria-current]")).toHaveCount(1);
});

test("mobile: the Plus sheet closes on Escape and on the backdrop", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await open(page);

  const more = page.locator(".profile-more");
  const sheet = more.locator(".profile-more-sheet");
  await more.locator("summary").click();
  await expect(sheet).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(sheet).toBeHidden();
  await expect(page.locator("body")).not.toHaveClass(/profile-more-open/);

  await more.locator("summary").click();
  await expect(sheet).toBeVisible();
  await page.locator(".profile-more-backdrop").click({ position: { x: 10, y: 10 } });
  await expect(sheet).toBeHidden();
});

test("resizing from mobile to desktop closes the sheet and restores the sidebar", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await open(page);
  await page.locator(".profile-more summary").click();
  await expect(page.locator(".profile-more-sheet")).toBeVisible();

  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(page.locator(".profile-bottombar")).toBeHidden();
  await expect(page.locator(".profile-sidebar")).toBeVisible();
  await expect(page.locator("body")).not.toHaveClass(/profile-more-open/);
});

test("the profile resume card keeps its two-column layout at every width", async ({ page }) => {
  for (const width of [1280, 800, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await open(page);

    const card = page.locator("#reprendre");
    await expect(card).toBeVisible();
    const cover = (await card.locator(".resume-cover").boundingBox())!;
    const main = (await card.locator(".resume-main").boundingBox())!;
    // Depuis S03, la carte reste compacte en deux colonnes sur mobile :
    // pochette 96 px à gauche, texte à droite, actions pleine largeur dessous.
    expect(cover.x + cover.width).toBeLessThanOrEqual(main.x);
    expect(main.width).toBeGreaterThan(width > 640 ? 240 : 150);
  }
});

test("the home resume hero keeps its own compact layout on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await openHome(page);
  const cover = (await page.locator("#resume-card .resume-cover").boundingBox())!;
  const copy = (await page.locator("#resume-card .resume-copy").boundingBox())!;
  const actions = (await page.locator("#resume-card .resume-actions").boundingBox())!;
  expect(cover.x + cover.width).toBeLessThanOrEqual(copy.x);
  expect(copy.x + copy.width).toBeLessThanOrEqual(actions.x);
  expect(cover.width).toBeGreaterThan(150);

  await page.setViewportSize({ width: 390, height: 800 });
  await openHome(page);
  const coverMobile = (await page.locator("#resume-card .resume-cover").boundingBox())!;
  const copyMobile = (await page.locator("#resume-card .resume-copy").boundingBox())!;
  // Sous 560 px, la carte du catalogue reste compacte en deux colonnes
  // (main.library:not(.home) .home-resume) : pochette à gauche, texte à droite.
  expect(coverMobile.x + coverMobile.width).toBeLessThanOrEqual(copyMobile.x);
  expect(copyMobile.width).toBeGreaterThan(150);
});

test("loading /profil without a hash neither rewrites the URL nor scrolls", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  await expect(page).toHaveURL("http://profil.test/profil");
  await expect(page.locator("#tab-en-cours")).toHaveAttribute("aria-selected", "true");
  expect(await page.evaluate(() => window.scrollY)).toBe(0);
});

test("the desktop shell uses the available width", async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await open(page);

  const shell = (await page.locator(".profile-shell").boundingBox())!;
  const content = (await page.locator(".profile-content").boundingBox())!;
  expect(shell.width).toBeGreaterThan(1200);
  expect(content.width).toBeGreaterThan(900);
});

test("mobile: the Plus sheet traps focus and restores it on Escape", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await open(page);

  const summary = page.locator(".profile-more summary");
  // The sheet also holds the sign-out button: the trap covers every focusable.
  const items = page.locator(".profile-more-sheet a, .profile-more-sheet button");
  await summary.click();
  await expect(items.first()).toBeFocused();

  await page.keyboard.press("Shift+Tab");
  await expect(items.last()).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(items.first()).toBeFocused();

  await page.keyboard.press("Escape");
  await expect(summary).toBeFocused();
});

test("profile controls reach the 44 px touch target at every width", async ({ page }) => {
  for (const width of [390, 768, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    await open(page);
    for (const selector of [".tab", ".profile-logout-button", ".profile-sidebar-link", ".profile-bottom-link"]) {
      const locator = page.locator(`${selector}:visible`).first();
      if (await locator.count() === 0) continue; // hidden at this width
      const box = (await locator.boundingBox())!;
      expect(box.height, `${selector} at ${width}px`).toBeGreaterThanOrEqual(44);
    }
  }
});

test("the navigation has no serious accessibility violations on desktop", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.filter((v) => v.impact === "critical" || v.impact === "serious")).toEqual([]);
});

test("the mobile bottom bar and Plus sheet have no serious accessibility violations", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await open(page);
  await page.locator(".profile-more summary").click();
  const results = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa"]).analyze();
  expect(results.violations.filter((v) => v.impact === "critical" || v.impact === "serious")).toEqual([]);
});
