import { defineConfig, devices } from '@playwright/test';

/**
 * Configuration Playwright pour les smoke tests E2E du frontend Audiobooks.
 *
 * Les tests s'exécutent contre le serveur de développement Vite : aucune
 * dépendance à un backend réel, les appels `/api/**` sont mockés dans les
 * scénarios (`page.route`).
 */
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  // Pas de retry : les smoke tests sont déterministes (API mockée, pas de
  // réseau réel). Rejouer un test en échec masquerait une flakiness réelle au
  // lieu de la révéler ; les rapports et traces restent archivés en CI.
  retries: 0,
  reporter: process.env.CI
    ? [['list'], ['html', { open: 'never' }]]
    : [['list']],
  use: {
    baseURL: 'http://127.0.0.1:4173',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: {
    command: 'npm run dev -- --host 127.0.0.1 --port 4173',
    url: 'http://127.0.0.1:4173',
    reuseExistingServer: !process.env.CI,
    timeout: 120_000,
  },
});
