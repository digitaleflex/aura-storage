import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

/** S07 — the sensitive zone requires an explicit typed confirmation. */
const css = fileURLToPath(new URL("../../api/portal_assets/portal.css", import.meta.url));
const script = fileURLToPath(new URL("../../api/portal_assets/account-settings.js", import.meta.url));

const html = `<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Compte</title></head><body>
<section class="profile-card danger-card sensitive-zone" id="supprimer">
  <p class="section-tag danger-tag">Zone sensible · Paramètres du compte</p>
  <h2>Supprimer mon compte</h2>
  <p>Suppression définitive des données associées.</p>
  <div class="profile-actions"><button type="button" class="danger-button" data-open-delete>Supprimer mon compte</button></div>
  <noscript><form method="post" action="/profil/supprimer" data-confirm="Supprimer définitivement votre compte"><button class="danger-button" type="submit">Supprimer mon compte</button></form></noscript>
  <dialog id="account-delete-dialog" aria-labelledby="delete-dialog-title">
    <h3 id="delete-dialog-title">Confirmer la suppression définitive</h3>
    <p>Cette opération ne peut pas être annulée.</p>
    <label for="delete-confirm-text">Saisissez SUPPRIMER pour confirmer</label>
    <input id="delete-confirm-text" type="text" autocomplete="off" maxlength="20">
    <div class="dialog-actions">
      <button type="button" class="button-secondary" data-close-delete>Annuler</button>
      <form method="post" action="/profil/supprimer"><button class="danger-button" id="delete-confirm-button" type="submit" disabled>Confirmer la suppression</button></form>
    </div>
  </dialog>
</section></body></html>`;

async function open(page: import("@playwright/test").Page) {
  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.hostname === "compte.test") {
      return route.fulfill({ status: 200, contentType: "text/html", body: html });
    }
    return route.abort();
  });
  await page.goto("http://compte.test/profil");
  await page.addStyleTag({ path: css });
  await page.addScriptTag({ path: script });
}

test("the destructive action needs two explicit steps", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await open(page);

  const dialog = page.locator("#account-delete-dialog");
  const confirm = page.locator("#delete-confirm-button");
  await expect(dialog).toBeHidden();

  await page.locator("[data-open-delete]").click();
  await expect(dialog).toBeVisible();
  await expect(confirm).toBeDisabled();

  await page.locator("#delete-confirm-text").fill("SUPPRI");
  await expect(confirm).toBeDisabled();

  await page.locator("#delete-confirm-text").fill("supprimer");
  await expect(confirm).toBeEnabled();
});

test("cancel closes the dialog without submitting", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);

  await page.locator("[data-open-delete]").click();
  await expect(page.locator("#account-delete-dialog")).toBeVisible();
  await page.locator("[data-close-delete]").click();
  await expect(page.locator("#account-delete-dialog")).toBeHidden();

  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  expect(overflow).toBeLessThanOrEqual(1);
});
