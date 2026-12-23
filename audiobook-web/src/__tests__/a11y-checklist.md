# Checklist d'accessibilité — AURA Audiobooks (EPIC UX-01)

## Statut de vérification (mise à jour)

- **Automatisé (axe-core + Vitest/jsdom)** : `src/__tests__/a11y.test.tsx` exécute axe sur
  Button, Badge, Input, Card, Tabs, Sidebar, BottomNav, SkipLink, EmptyState,
  ErrorState, Skeleton, Dialog et Toast. Ce qui est coché ci-dessous ne l'est que
  sur cette base.
- **Non vérifiable sous jsdom** : les contrastes de couleur (`color-contrast` est
  désactivée), le focus visible, la navigation clavier réelle, le zoom/reflow et
  les lecteurs d'écran restent **manuels**.
- **E2E Playwright** : scénarios écrits (`e2e/smoke.spec.ts`) mais **non exécutés**
  dans cet environnement (bibliothèques système du navigateur absentes, pas de
  sudo, `docker run` non autorisé). À exécuter en CI ou sur un poste disposant des
  dépendances.
- **Lighthouse Accessibility ≥ 90** : non exécuté.
- **Blocage résolu** : `src/data/books.ts` était ignoré par le motif `data/` de
  `.gitignore`. Une exception ciblée a été ajoutée et le fichier est désormais
  suivi par Git ; un checkout neuf contient donc les sources nécessaires au
  build et aux tests E2E.

## Critères WCAG 2.1 AA à vérifier

### Perceptible
- [ ] 1.1.1 Contenu non textuel : images de couverture ont un `alt` pertinent ou sont décoratives (`aria-hidden`).
- [ ] 1.3.1 Info et relations : structure de titres (h1→h2→h3) cohérente ; landmarks (header, nav, main, footer).
- [ ] 1.3.2 Ordre séquentiel significatif : ordre DOM logique.
- [ ] 1.4.1 Utilisation de la couleur : l'information n'est pas transmise uniquement par la couleur (badges accompagnés d'icônes/texte).
- [ ] 1.4.3 Contraste (minimum) : texte normal ≥ 4.5:1, texte large ≥ 3:1. Paires à vérifier : texte principal / fond, texte secondaire / fond, accent / fond, texte sur accent.
- [ ] 1.4.4 Redimensionnement du texte : jusqu'à 200 % sans perte de contenu.
- [ ] 1.4.10 Reflow : pas de défilement horizontal à 320px de largeur.
- [ ] 1.4.11 Contraste des éléments non textuels : composants UI et états de focus ≥ 3:1.
- [ ] 1.4.12 Espacement du texte : respecte les surcharges utilisateur.
- [ ] 1.4.13 Contenu au survol ou au focus : info-bulles masquables.

### Utilisable
- [ ] 2.1.1 Clavier : toutes les fonctionnalités accessibles au clavier.
- [ ] 2.1.2 Pas de piège au clavier : le focus peut sortir des modales (Échap).
- [ ] 2.4.1 Contourner des blocs : lien d'évitement « Aller au contenu principal » présent et fonctionnel.
- [ ] 2.4.3 Parcours du focus : ordre logique.
- [ ] 2.4.4 Fonction du lien : libellés de liens explicites.
- [ ] 2.4.6 En-têtes et libellés : descriptifs.
- [ ] 2.4.7 Focus visible : styles `:focus-visible` cohérents sur tous les éléments interactifs.
- [ ] 2.5.5 Cible de pointage : cibles tactiles ≥ 44×44 px.
- [ ] 2.5.3 Libellé dans le nom : texte visible inclus dans le nom accessible.

### Compréhensible
- [x] 3.1.1 Langue de la page : `<html lang="fr">` (vérifié statiquement dans `index.html`).
- [ ] 3.2.1 Au focus : pas de changement de contexte inattendu.
- [ ] 3.2.2 À la saisie : pas de changement de contexte inattendu.
- [ ] 3.3.1 Identification des erreurs : messages d'erreur associés aux champs.
- [ ] 3.3.2 Étiquettes ou instructions : labels présents.

### Robuste
- [ ] 4.1.1 Analyse syntaxique : HTML valide.
- [x] 4.1.2 Nom, rôle, valeur : ARIA correct sur les composants (tabs, dialog, nav) — vérifié par axe sur les composants testés.
- [x] 4.1.3 Messages de statut : régions aria-live pour les toasts et annonces (Toast `role="alert"` / `aria-live="assertive"` et `announceToScreenReader` vérifiés statiquement).

## Navigation clavier

- Tab / Shift+Tab : parcours linéaire des éléments interactifs.
- Entrée / Espace : activation des boutons et liens.
- Échap : fermeture des dialogues et menus.
- Flèches gauche/droite : navigation dans les onglets (Tabs).
- Lien d'évitement : premier élément focusable, cible `#main-content`.

## prefers-reduced-motion

- Toutes les transitions et animations désactivées (durée 0ms).
- Animation d'entrée de Dialog désactivée.
- Transitions d'ambiance/thème désactivées.

## Tests lecteurs d'écran

- NVDA + Firefox (Windows), VoiceOver + Safari (macOS/iOS), TalkBack (Android).
- Vérifier les annonces des toasts (aria-live assertive).
- Vérifier les régions landmark (banner, navigation, main, contentinfo).
- Vérifier le focus initial dans la boîte de dialogue.

## Vérification automatisée

Commande : `npm run test:a11y` (ou `npm run test`, qui inclut le fichier).

- [ ] **Partiel** : aucune violation axe sur les composants cœur testés : Button, Badge,
  Input, Card, Tabs, Sidebar, BottomNav, SkipLink, EmptyState, ErrorState, Skeleton,
  Dialog, Toast (`src/__tests__/a11y.test.tsx`). Ce statut reste partiel car
  `color-contrast` est désactivé sous jsdom (pas de layout ni de peinture) et les
  écrans complets ne sont pas couverts. Les contrastes WCAG AA restent à vérifier
  manuellement (Lighthouse, Playwright + axe ou outil dédié).
- [ ] Aucune violation axe sur les écrans complets (Accueil, Bibliothèque, Lecteur,
  Onboarding, Réglages) : aucun test d'écran automatisé pour l'instant.
- [ ] Lighthouse Accessibility ≥ 90 : non exécuté.

Règles axe désactivées sous jsdom : `color-contrast` (pas de layout ni de peinture
dans jsdom). Les contrastes WCAG AA doivent être vérifiés autrement (Lighthouse,
Playwright + axe, ou outil de contraste).
