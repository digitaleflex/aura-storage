import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

/**
 * Browser-level coverage of the "Ma bibliothèque" tabs and the "Mes
 * tendances" folding (#440/#441/#444/#448). The markup mirrors what
 * api/public_ui.py renders; only the asset under test is loaded.
 */
const tabsScript = fileURLToPath(
  new URL("../../api/portal_assets/library-tabs.js", import.meta.url),
);

const tabs = [
  ["en-cours", "En cours", "2"],
  ["termines", "Terminés", "1"],
  ["favoris", "Favoris", "0"],
  ["marque-pages", "Marque-pages", "3"],
  ["listes", "Listes", "1"],
];

const pageHtml = `<!doctype html><html lang="fr"><head><meta charset="utf-8"></head><body>
<div class="library-tabs" data-tabs>
  <div class="tablist" role="tablist" aria-label="Ma bibliothèque">
    ${tabs
      .map(
        ([slug, label, count], index) =>
          `<a class="tab" role="tab" id="tab-${slug}" href="#panel-${slug}" ` +
          `aria-controls="panel-${slug}" aria-selected="${index === 0}" ` +
          `tabindex="${index === 0 ? 0 : -1}" aria-label="${label}, ${count}">` +
          `${label} <span class="tab-count">${count}</span></a>`,
      )
      .join("\n")}
  </div>
  ${tabs
    .map(
      ([slug, label]) =>
        `<section class="tab-panel" id="panel-${slug}" role="tabpanel" ` +
        `aria-labelledby="tab-${slug}" tabindex="0"><h3>${label}</h3></section>`,
    )
    .join("\n")}
  <details class="figures-details" open><summary>Voir mes tendances</summary><p>12 semaines</p></details>
</div>
</body></html>`;

async function openTabs(page: import("@playwright/test").Page) {
  await page.setContent(pageHtml);
  await page.addScriptTag({ path: tabsScript });
}

test("only the first panel is visible and the tabs are roving", async ({ page }) => {
  await openTabs(page);
  await expect(page.locator("#tab-en-cours")).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("#tab-en-cours")).toHaveAttribute("tabindex", "0");
  await expect(page.locator("#tab-termines")).toHaveAttribute("tabindex", "-1");
  await expect(page.locator("#panel-en-cours")).toBeVisible();
  await expect(page.locator("#panel-termines")).toBeHidden();
});

test("arrow keys, Home and End move focus and selection", async ({ page }) => {
  await openTabs(page);
  await page.locator("#tab-en-cours").focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.locator("#tab-termines")).toBeFocused();
  await expect(page.locator("#tab-termines")).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("#panel-termines")).toBeVisible();
  await expect(page.locator("#panel-en-cours")).toBeHidden();
  await page.keyboard.press("End");
  await expect(page.locator("#tab-listes")).toBeFocused();
  await page.keyboard.press("Home");
  await expect(page.locator("#tab-en-cours")).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(page.locator("#tab-listes")).toBeFocused();
});

test("clicking a tab selects it and remembers it in the URL", async ({ page }) => {
  await openTabs(page);
  await page.getByRole("tab", { name: /^Favoris/ }).click();
  await expect(page.locator("#tab-favoris")).toHaveAttribute("aria-selected", "true");
  await expect(page.locator("#panel-favoris")).toBeVisible();
  expect(new URL(page.url()).hash).toBe("#panel-favoris");
});

test("trends are folded on mobile and stay open on desktop", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await openTabs(page);
  await expect(page.locator(".figures-details")).not.toHaveAttribute("open", "");

  await page.setViewportSize({ width: 1280, height: 800 });
  await openTabs(page);
  await expect(page.locator(".figures-details")).toHaveAttribute("open", "");
});
