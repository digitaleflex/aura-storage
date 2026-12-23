import type { Page } from '@playwright/test';

/**
 * Données et libellés partagés par les scénarios E2E.
 *
 * Centraliser ces valeurs évite que les tests se désynchronisent du produit
 * lorsqu'un libellé ou un slug change : une seule constante à mettre à jour.
 */

/** Slug du livre de démonstration utilisé par les scénarios. */
export const BOOK_SLUG = 'eveil-interieur';

/** Libellés accessibles attendus dans l'interface. */
export const UI_LABELS = {
  skipLink: 'Aller au contenu principal',
  libraryTitle: 'Ma bibliothèque',
  favoritesTab: 'Favoris',
  closePlayer: 'Fermer le lecteur',
  playbackPosition: 'Position de lecture',
} as const;

/** Flux de recommandations vide renvoyé par l'API mockée. */
export const EMPTY_FEED = {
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

/** Intercepte toutes les requêtes `/api/**` pour ne dépendre d'aucun backend. */
export async function mockApi(page: Page): Promise<void> {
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
        url.includes('/api/v1/downloads') ||
        url.includes('/api/v1/favorites'))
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

    // Un GET non mocké doit échouer bruyamment : un 204 silencieux ferait
    // passer l'écran en erreur sans indiquer la requête manquante.
    if (request.method() === 'GET') {
      return route.fulfill({
        status: 404,
        contentType: 'application/json',
        body: JSON.stringify({ message: `unmocked GET ${url}` }),
      });
    }

    // Mutations (événements de recommandation, préférences, etc.) : succès vide.
    return route.fulfill({ status: 204 });
  });
}
