import { expect, test } from "@playwright/test";
import { fileURLToPath } from "node:url";

/**
 * Browser-level coverage of the listening calendar (#445/#448): the scroll
 * region opens on the most recent week and a touched day updates the status
 * hint. The markup mirrors api/public_ui.py.
 */
const calendarScript = fileURLToPath(
  new URL("../../api/portal_assets/calendar.js", import.meta.url),
);

const pageHtml = `<!doctype html><html lang="fr"><head><meta charset="utf-8"></head><body>
<div class="calendar-scroll" tabindex="0" role="region" data-calendar-scroll
  aria-label="Calendrier défilant, le jour le plus récent est à droite"
  style="width:180px;overflow-x:auto">
  <div style="width:1200px;height:40px">53 semaines</div>
</div>
<p id="calendar-hint" role="status">Survolez ou touchez un jour pour voir le détail.</p>
<ol>
  <li class="cal-day" data-cal-day data-label="Mardi 3 juin · 42 min"></li>
  <li class="cal-day" data-cal-day data-label="Mercredi 4 juin · aucune écoute"></li>
</ol>
</body></html>`;

test("the calendar opens on the latest week and a day click updates the hint", async ({ page }) => {
  await page.setContent(pageHtml);
  await page.addScriptTag({ path: calendarScript });

  const scroll = page.locator("[data-calendar-scroll]");
  const position = await scroll.evaluate((node) => ({
    left: node.scrollLeft,
    max: node.scrollWidth - node.clientWidth,
  }));
  expect(position.max).toBeGreaterThan(0);
  expect(position.left).toBe(position.max);

  await page.locator('[data-cal-day][data-label="Mardi 3 juin · 42 min"]').click();
  await expect(page.locator("#calendar-hint")).toHaveText("Mardi 3 juin · 42 min");
  await page.locator('[data-cal-day][data-label="Mercredi 4 juin · aucune écoute"]').click();
  await expect(page.locator("#calendar-hint")).toHaveText("Mercredi 4 juin · aucune écoute");
});
