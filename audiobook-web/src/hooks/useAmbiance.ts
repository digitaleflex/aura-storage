import { useCallback, useEffect, useState } from 'react';

export type Ambiance = 'discover' | 'learn' | 'relax' | 'night';
export type Theme = 'light' | 'dark' | 'system';

const AMBIANCE_KEY = 'aura-ambiance';
const THEME_KEY = 'aura-theme';

const AMBIANCES: Ambiance[] = ['discover', 'learn', 'relax', 'night'];
const THEMES: Theme[] = ['light', 'dark', 'system'];

function readStoredAmbiance(): Ambiance {
  try {
    const value = localStorage.getItem(AMBIANCE_KEY);
    if (value && (AMBIANCES as string[]).includes(value)) {
      return value as Ambiance;
    }
  } catch {
    // ignore storage errors
  }
  return 'discover';
}

function readStoredTheme(): Theme {
  try {
    const value = localStorage.getItem(THEME_KEY);
    if (value && (THEMES as string[]).includes(value)) {
      return value as Theme;
    }
  } catch {
    // ignore storage errors
  }
  return 'dark';
}

function applyAmbianceToDom(ambiance: Ambiance): void {
  document.documentElement.setAttribute('data-aura-ambiance', ambiance);
}

function applyThemeToDom(theme: Theme): void {
  if (theme === 'system') {
    document.documentElement.removeAttribute('data-theme');
  } else {
    document.documentElement.setAttribute('data-theme', theme);
  }
}

export interface UseAmbianceResult {
  ambiance: Ambiance;
  theme: Theme;
  setAmbiance: (ambiance: Ambiance) => void;
  setTheme: (theme: Theme) => void;
}

export function useAmbiance(): UseAmbianceResult {
  const [ambiance, setAmbianceState] = useState<Ambiance>(readStoredAmbiance);
  const [theme, setThemeState] = useState<Theme>(readStoredTheme);

  useEffect(() => {
    applyAmbianceToDom(ambiance);
  }, [ambiance]);

  useEffect(() => {
    applyThemeToDom(theme);
  }, [theme]);

  const setAmbiance = useCallback((next: Ambiance) => {
    setAmbianceState(next);
    try {
      localStorage.setItem(AMBIANCE_KEY, next);
    } catch {
      // ignore storage errors
    }
    applyAmbianceToDom(next);
  }, []);

  const setTheme = useCallback((next: Theme) => {
    setThemeState(next);
    try {
      localStorage.setItem(THEME_KEY, next);
    } catch {
      // ignore storage errors
    }
    applyThemeToDom(next);
  }, []);

  useEffect(() => {
    const handler = (event: StorageEvent) => {
      if (event.key === AMBIANCE_KEY && event.newValue) {
        if ((AMBIANCES as string[]).includes(event.newValue)) {
          setAmbianceState(event.newValue as Ambiance);
          applyAmbianceToDom(event.newValue as Ambiance);
        }
      }
      if (event.key === THEME_KEY && event.newValue) {
        if ((THEMES as string[]).includes(event.newValue)) {
          setThemeState(event.newValue as Theme);
          applyThemeToDom(event.newValue as Theme);
        }
      }
    };
    window.addEventListener('storage', handler);
    return () => window.removeEventListener('storage', handler);
  }, []);

  return { ambiance, theme, setAmbiance, setTheme };
}

export const AMBIANCE_LIST: Ambiance[] = AMBIANCES;
export const THEME_LIST: Theme[] = THEMES;