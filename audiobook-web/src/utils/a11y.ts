import React from 'react';

// Réexport du composant SkipLink pour commodité d'import depuis les utilitaires.
export { SkipLink } from '../components/ui/SkipLink';
export type { SkipLinkProps } from '../components/ui/SkipLink';

/**
 * Sélecteur CSS des éléments focusables utilisés pour le piège de focus.
 */
export const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export const VISUALLY_HIDDEN_CLASS = 'visually-hidden';

/**
 * Retourne la liste des éléments focusables contenus dans un conteneur.
 */
export function getFocusableElements(container: HTMLElement | null): HTMLElement[] {
  if (!container) return [];
  return Array.from(container.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR));
}

/**
 * Piège de focus : maintient le focus à l'intérieur du conteneur lors d'un Tab.
 * À appeler dans un gestionnaire d'événement keydown.
 */
export function trapFocus(container: HTMLElement | null, event: KeyboardEvent): void {
  if (!container || event.key !== 'Tab') return;
  const focusables = getFocusableElements(container);
  if (focusables.length === 0) {
    event.preventDefault();
    return;
  }
  const first = focusables[0];
  const last = focusables[focusables.length - 1];
  const active = document.activeElement as HTMLElement | null;

  if (event.shiftKey) {
    if (active === first || !container.contains(active)) {
      event.preventDefault();
      last.focus();
    }
  } else {
    if (active === last || !container.contains(active)) {
      event.preventDefault();
      first.focus();
    }
  }
}

/**
 * Hook React réutilisable pour piéger le focus dans un conteneur (modales, dialogues).
 */
export function useFocusTrap(
  containerRef: React.RefObject<HTMLElement>,
  active: boolean,
): void {
  React.useEffect(() => {
    if (!active) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key !== 'Tab') return;
      trapFocus(containerRef.current, e);
    };
    document.addEventListener('keydown', handler);
    return () => document.removeEventListener('keydown', handler);
  }, [active, containerRef]);
}

/**
 * Annonce un message aux lecteurs d'écran via une région aria-live.
 */
export function announceToScreenReader(
  message: string,
  politeness: 'polite' | 'assertive' = 'polite',
): void {
  if (typeof document === 'undefined') return;
  const REGION_ID = 'aura-a11y-announcer';
  let region = document.getElementById(REGION_ID) as HTMLDivElement | null;
  if (!region) {
    region = document.createElement('div');
    region.id = REGION_ID;
    region.className = VISUALLY_HIDDEN_CLASS;
    region.setAttribute('role', 'status');
    region.setAttribute('aria-live', politeness);
    region.setAttribute('aria-atomic', 'true');
    document.body.appendChild(region);
  }
  region.setAttribute('aria-live', politeness);
  // Forcer la ré-annonce en vidant puis remplissant la région.
  region.textContent = '';
  if ((region as any)._timer) clearTimeout((region as any)._timer);
  (region as any)._timer = window.setTimeout(() => {
    if (region) region.textContent = message;
    (region as any)._timer = null;
  }, 50);
}

export default {
  FOCUSABLE_SELECTOR,
  VISUALLY_HIDDEN_CLASS,
  getFocusableElements,
  trapFocus,
  useFocusTrap,
  announceToScreenReader,
};