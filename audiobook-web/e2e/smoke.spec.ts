import { test, expect, type Page } from '@playwright/test';

/**
 * Smoke tests E2E du frontend Audiobooks.
 *
 * Aucun backend réel n'est requis : toutes les requêtes `/api/**` sont
 * interceptées. Les données métier des écrans sont pour l'instant locales
 * (mocks), ce qui suffit à vérifier le rendu et la navigation.
 */

const EMPTY_FEED = {
  items: [],
  sections: [],
  meta: {
    limit: 12,
    exclude_library: false,
    candidate_count: 0,
    has_explicit_preferences: false,
    has_history: false,
    personalized: false,
    section_counts: {},
  },
};

async function mockApi(page: Page): Promise<void> {
  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const url = request.url();

    if (request.method() === 'GET' && url.includes('/me/recommendations')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify(EMPTY_FEED),
      });
    }

    // Library screen: these GETs expect a JSON envelope, not a 204.
    if (
      request.method() === 'GET' &&
      (url.includes('/api/v1/library') ||
        url.includes('/api/v1/history') ||
        url.includes('/api/v1/downloads'))
    ) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ items: [] }),
      });
    }

    if (request.method() === 'GET' && url.includes('/announcements')) {
      return route.fulfill({
        status: 200,
        contentType: 'application/json',
        body: JSON.stringify({ announcements: [] }),
      });
    }

    // Mutations (événements de recommandation, préférences, etc.) : succès vide.
    return route.fulfill({ status: 204 });
  });
}

test.beforeEach(async ({ page }) => {
  await mockApi(page);
});

test('accueil : contenu principal et lien d’évitement', async ({ page }) => {
  await page.goto('/');

  await expect(page.getByRole('heading', { level: 1 })).toContainText('AURA');
  await expect(page.getByRole('main')).toBeVisible();
  await expect(
    page.getByRole('link', { name: 'Aller au contenu principal' }),
  ).toHaveCount(1);
});

test('bibliothèque : titre et navigation par onglets', async ({ page }) => {
  await page.goto('/bibliotheque');

  await expect(
    page.getByRole('heading', { name: 'Ma bibliothèque' }),
  ).toBeVisible();

  const favorites = page.getByRole('tab', { name: 'Favoris' });
  await favorites.click();
  await expect(favorites).toHaveAttribute('aria-selected', 'true');
});

test('lecteur : ouverture d’un livre et contrôles principaux', async ({ page }) => {
  await page.goto('/ecoute/eveil-interieur');

  await expect(page.getByRole('heading', { level: 1 })).toBeVisible({
    timeout: 15_000,
  });
  await expect(
    page.getByRole('button', { name: 'Fermer le lecteur' }),
  ).toBeVisible();
  await expect(
    page.getByRole('slider', { name: 'Position de lecture' }),
  ).toBeVisible();
});
