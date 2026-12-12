import { test, expect } from "@playwright/test";
import type { Page } from "@playwright/test";

/**
 * Object status pills follow the « Nuit & Aurore » semantics in both themes:
 * « Disponible » is Menthe (--ok), and « Supprimé » stays neutral grey
 * (--faint). An old mock-up showed « Supprimé » with the green success dot;
 * this guards against that ever reaching the console.
 */

const now = 1792000000;
const item = (id: string, name: string, status: string) => ({
  id,
  display_name: name,
  content_type: "image/png",
  size_bytes: 1_700_000,
  checksum_sha256: "a".repeat(64),
  status,
  folder_id: null,
  created_at: now,
  updated_at: now,
  tags: [],
});

async function openFiles(page: Page, theme: "dark" | "light") {
  await page.addInitScript((t) => localStorage.setItem("aura-theme", t), theme);
  await page.route(/\/api\/v1\/objects(\?.*)?$/, (route) =>
    route.request().method() === "GET"
      ? route.fulfill({
          json: {
            items: [
              item("o1", "supprime.png", "deleted"),
              item("o2", "disponible.png", "available"),
            ],
          },
        })
      : route.continue(),
  );
  await page.goto("/login");
  await page.getByLabel("Identifiant").fill("admin");
  await page.getByLabel("Mot de passe").fill("local-smoke-test-password");
  await page.getByRole("button", { name: "Se connecter", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Mes fichiers" })).toBeVisible();
}

/** Resolved colour of a CSS custom property, as the browser paints it. */
async function tokenColor(page: Page, token: string): Promise<string> {
  return page.evaluate((name) => {
    const probe = document.createElement("span");
    probe.style.color = `var(${name})`;
    document.body.appendChild(probe);
    const value = getComputedStyle(probe).color;
    probe.remove();
    return value;
  }, token);
}

async function pill(page: Page, label: string) {
  const el = page.locator(".status", { hasText: label }).first();
  await expect(el).toBeVisible();
  return el.evaluate((node) => ({
    dot: getComputedStyle(node, "::before").backgroundColor,
    text: getComputedStyle(node).color,
  }));
}

for (const theme of ["dark", "light"] as const) {
  test(`« Supprimé » stays neutral and « Disponible » is the success colour (${theme})`, async ({
    page,
  }) => {
    await openFiles(page, theme);
    const ok = await tokenColor(page, "--ok");
    const faint = await tokenColor(page, "--faint");

    const deleted = await pill(page, "Supprimé");
    expect(deleted.dot).toBe(faint);
    expect(deleted.dot).not.toBe(ok);
    expect(deleted.text).not.toBe(ok);

    const available = await pill(page, "Disponible");
    expect(available.dot).toBe(ok);
  });
}
