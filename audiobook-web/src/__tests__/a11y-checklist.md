# Checklist d'accessibilité — AURA Audiobooks (EPIC UX-01)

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
- [ ] 3.1.1 Langue de la page : `<html lang="fr">`.
- [ ] 3.2.1 Au focus : pas de changement de contexte inattendu.
- [ ] 3.2.2 À la saisie : pas de changement de contexte inattendu.
- [ ] 3.3.1 Identification des erreurs : messages d'erreur associés aux champs.
- [ ] 3.3.2 Étiquettes ou instructions : labels présents.

### Robuste
- [ ] 4.1.1 Analyse syntaxique : HTML valide.
- [ ] 4.1.2 Nom, rôle, valeur : ARIA correct sur les composants (tabs, dialog, nav).
- [ ] 4.1.3 Messages de statut : régions aria-live pour les toasts et annonces.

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

- Aucune violation axe sur les composants cœur (Button, Card, Input, Badge, Tabs, Dialog, Toast, EmptyState, ErrorState, Skeleton, Sidebar, BottomNav, SkipLink).
- Lighthouse Accessibility ≥ 90.