import { test, expect } from '@playwright/test';
import { BOOK_SLUG, UI_LABELS, mockApi } from './fixtures';

/**
 * Smoke tests E2E du frontend Audiobooks.
 *
 * Aucun backend réel n'est requis : toutes les requêtes `/api/**` sont
 * interceptées (voir `fixtures.ts`). Les données métier des écrans sont pour
 * l'instant locales (mocks), ce qui suffit à vérifier le rendu et la navigation.
 */

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test('accueil : contenu principal et lien d’évitement', async ({ page }) => {
  await page.goto('/');

  await expect(page.getByRole('heading', { level: 1 })).toContainText('AURA');
  await expect(page.getByRole('main')).toBeVisible();
  await expect(
    page.getByRole('link', { name: UI_LABELS.skipLink }),
  ).toHaveCount(1);
});

test('bibliothèque : titre et navigation par onglets', async ({ page }) => {
  await page.goto('/bibliotheque');

  await expect(
    page.getByRole('heading', { name: UI_LABELS.libraryTitle }),
  ).toBeVisible();

  const favorites = page.getByRole('tab', { name: UI_LABELS.favoritesTab });
  await favorites.click();
  await expect(favorites).toHaveAttribute('aria-selected', 'true');
});

test('lecteur : ouverture d’un livre et contrôles principaux', async ({
  page,
}) => {
  await page.goto(`/ecoute/${BOOK_SLUG}`);

  await expect(page.getByRole('heading', { level: 1 })).toBeVisible({
    timeout: 15_000,
  });
  await expect(
    page.getByRole('button', { name: UI_LABELS.closePlayer }),
  ).toBeVisible();
  await expect(
    page.getByRole('slider', { name: UI_LABELS.playbackPosition }),
  ).toBeVisible();
});
