# AURA — Registre des anomalies

Aucune anomalie P0 ou P1.

| ID | Série | Gravité | Description | Emplacement | Responsable | Statut |
|---|---|---|---|---|---|---|
| AURA-REV-001 | S08 | P3 | L'objectif « cibles tactiles ≥ 44 px » n'est pas tenu sur tablette/desktop : de nombreux contrôles (onglets, boutons Terminer/Recommencer/Retirer, bascule liste/grille, « Déconnexion ») mesurent 40 px de haut entre 641 et 1440 px. Conforme WCAG 2.5.8 AA (minimum 24 px) mais inférieur à l'objectif annoncé. | `api/portal_assets/portal.css` | Équipe UI | OPEN |
| AURA-REV-002 | globale | P2 (process) | `AURA_Cahier_Refonte_UX_UI.md` absent de l'environnement : la conformité aux exigences du cahier ne peut pas être validée, seulement celle des objectifs des rapports de série. | hors dépôt | Product owner | OPEN |
| AURA-REV-003 | S11 | P3 | Écart entre le rapport (1083 passed / 47 skipped) et la mesure (1084 / 46). Lié à des skips dépendant de l'environnement, pas à la branche. | `docs/ui-refactor/series-s11.md` | Équipe UI | OPEN |
| AURA-REV-004 | S11 | P3 | Les specs E2E `profile-sidebar`/`library-manager`/`account-delete` chargent des fixtures `setContent` reproduisant le markup, pas la page réellement rendue par le serveur. Mitigé : j'ai vérifié que le markup du conteneur contient bien les mêmes structures, et le rendu réel a été testé visuellement. | `web/e2e/*.spec.ts` | Équipe UI | ACCEPTED_RISK |
| AURA-REV-005 | S02 | P3 | Le rapport d'intégration est antérieur aux derniers commits de correction (`5391826`) ; il ne décrit pas l'état exact examiné. | `docs/ui-refactor/integration-report.md` | Équipe UI | OPEN |
| AURA-REV-006 | S03 | P3 | Le hero « Reprendre » de l'accueil/du catalogue (classes `.resume-*` partagées) était écrasé par les règles de la carte du profil ; correctif de scoping déjà présent dans la branche, mais un débordement visuel du hero à 390 px existe aussi sur `main` (préexistant, hors périmètre de la refonte). | `api/portal_assets/portal.css` | Équipe UI | OPEN (préexistant) |

## Notes

- AURA-REV-001 : pas un échec WCAG ; à accepter explicitement ou à corriger (min-height 44 px sur les contrôles non textuels).
- AURA-REV-002 : bloque le sign-off fonctionnel final, pas la revue technique.
- AURA-REV-006 : documenté séparément conformément à la règle « problèmes préexistants ».
