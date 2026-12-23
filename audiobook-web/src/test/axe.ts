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

  // Garde-fou : axe ne signale aucune violation sur un conteneur vide, donc on
  // vérifie d'abord que le rendu a réellement produit du DOM à analyser.
  expect(container).not.toBeEmptyDOMElement();

  const results = await axe.run(container, { rules });

  const violations = results.violations.map((violation) => ({
    id: violation.id,
    impact: violation.impact,
    help: violation.help,
    targets: violation.nodes.map((node) => node.target.join(' ')),
  }));

  expect(violations).toEqual([]);

  // Une exécution vide signifierait qu'aucune règle n'a été évaluée : le test
  // serait vert sans rien prouver. Sur un composant purement textuel (Badge),
  // toutes les règles peuvent être « inapplicable » et `passes` être vide :
  // on exige donc qu'au moins une règle ait été évaluée, quel que soit son
  // résultat, plutôt qu'au moins une passe (qui serait un faux signal).
  const evaluatedRules =
    results.passes.length +
    results.inapplicable.length +
    results.incomplete.length +
    results.violations.length;
  expect(evaluatedRules).toBeGreaterThan(0);

  // `incomplete` = axe n'a pas pu trancher (souvent à cause des limites de
  // jsdom). On ne fait pas échouer le test, mais on les rend visibles.
  if (results.incomplete.length > 0) {
    const incomplete = results.incomplete.map((result) => ({
      id: result.id,
      help: result.help,
      targets: result.nodes.map((node) => node.target.join(' ')),
    }));
    console.warn(
      `[a11y] ${incomplete.length} règle(s) axe non concluante(s) sous jsdom :\n` +
        incomplete
          .map((result) => `- ${result.id} (${result.targets.join(', ')}): ${result.help}`)
          .join('\n'),
    );
  }
}
