import axe from 'axe-core';
import { expect } from 'vitest';

/**
 * Règles désactivées sous jsdom.
 *
 * jsdom ne calcule ni layout ni peinture : `color-contrast` ne peut pas être
 * évalué de façon fiable. Les contrastes WCAG AA restent à vérifier
 * manuellement (ou via Lighthouse / Playwright), voir a11y-checklist.md.
 */
const JSDOM_DISABLED_RULES = ['color-contrast'] as const;

export interface A11yOptions {
  rules?: Record<string, { enabled: boolean }>;
}

/**
 * Exécute axe-core sur un conteneur et échoue le test s'il reste des
 * violations. Les résultats sont réduits à l'essentiel pour un diff lisible.
 */
export async function expectNoA11yViolations(
  container: HTMLElement,
  options: A11yOptions = {},
): Promise<void> {
  const rules: Record<string, { enabled: boolean }> = {};
  for (const id of JSDOM_DISABLED_RULES) rules[id] = { enabled: false };
  Object.assign(rules, options.rules ?? {});

  const results = await axe.run(container, { rules });

  const violations = results.violations.map((violation) => ({
    id: violation.id,
    impact: violation.impact,
    help: violation.help,
    targets: violation.nodes.map((node) => node.target.join(' ')),
  }));

  expect(violations).toEqual([]);
}
