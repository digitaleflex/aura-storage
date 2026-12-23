import React from 'react';
import {
  migrateOnboardingToAccount,
  type MigrationResult,
} from './lib/migration';

export type OnboardingStep =
  | 'welcome'
  | 'intention'
  | 'interests'
  | 'recommendations'
  | 'preview'
  | 'done';

export type Intention = 'discover' | 'learn' | 'relax' | 'night';

export interface SavedItem {
  id: string;
  title: string;
  author: string;
  coverImage?: string;
  savedAt: string;
}

export interface OnboardingState {
  step: OnboardingStep;
  intention: Intention | null;
  interests: string[];
  savedItems: SavedItem[];
  selectedBookId: string | null;
  completed: boolean;
}

export interface OnboardingContextValue {
  state: OnboardingState;
  /** False when the browser refused to store the onboarding state locally. */
  persisted: boolean;
  setStep: (step: OnboardingStep) => void;
  setIntention: (intention: Intention | null) => void;
  toggleInterest: (interest: string) => void;
  setInterests: (interests: string[]) => void;
  setSelectedBook: (id: string | null) => void;
  saveItem: (item: Omit<SavedItem, 'savedAt'>) => void;
  removeItem: (id: string) => void;
  complete: () => void;
  reset: () => void;
  migrateToAccount: (
    extraSavedItems?: Omit<SavedItem, 'savedAt'>[],
  ) => Promise<MigrationResult>;
}

const STORAGE_KEY = 'aura-onboarding';

const DEFAULT_STATE: OnboardingState = {
  step: 'welcome',
  intention: null,
  interests: [],
  savedItems: [],
  selectedBookId: null,
  completed: false,
};

function readState(): { state: OnboardingState; persisted: boolean } {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { state: { ...DEFAULT_STATE }, persisted: true };
    const parsed = JSON.parse(raw) as Partial<OnboardingState>;
    return { state: { ...DEFAULT_STATE, ...parsed }, persisted: true };
  } catch {
    return { state: { ...DEFAULT_STATE }, persisted: false };
  }
}

function writeState(state: OnboardingState): boolean {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    return true;
  } catch {
    // The UI must not promise persistence the browser refused to provide.
    return false;
  }
}

const OnboardingContext = React.createContext<OnboardingContextValue | undefined>(undefined);

export const OnboardingProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [initial] = React.useState(readState);
  const [state, setState] = React.useState<OnboardingState>(initial.state);
  const [persisted, setPersisted] = React.useState(initial.persisted);
  const stateRef = React.useRef(state);
  stateRef.current = state;

  const update = React.useCallback((updater: (prev: OnboardingState) => OnboardingState) => {
    const next = updater(stateRef.current);
    stateRef.current = next;
    setState(next);
    setPersisted(writeState(next));
  }, []);

  const setStep = React.useCallback(
    (step: OnboardingStep) => update((prev) => ({ ...prev, step })),
    [update],
  );

  const setIntention = React.useCallback(
    (intention: Intention | null) => update((prev) => ({ ...prev, intention })),
    [update],
  );

  const setInterests = React.useCallback(
    (interests: string[]) => update((prev) => ({ ...prev, interests })),
    [update],
  );

  const toggleInterest = React.useCallback(
    (interest: string) => {
      update((prev) => {
        const exists = prev.interests.includes(interest);
        if (exists) {
          return { ...prev, interests: prev.interests.filter((i) => i !== interest) };
        }
        if (prev.interests.length >= 5) return prev;
        return { ...prev, interests: [...prev.interests, interest] };
      });
    },
    [update],
  );

  const setSelectedBook = React.useCallback(
    (id: string | null) => update((prev) => ({ ...prev, selectedBookId: id })),
    [update],
  );

  const saveItem = React.useCallback(
    (item: Omit<SavedItem, 'savedAt'>) => {
      update((prev) => {
        if (prev.savedItems.some((s) => s.id === item.id)) return prev;
        const next: SavedItem = { ...item, savedAt: new Date().toISOString() };
        return { ...prev, savedItems: [...prev.savedItems, next] };
      });
    },
    [update],
  );

  const removeItem = React.useCallback(
    (id: string) => {
      update((prev) => ({ ...prev, savedItems: prev.savedItems.filter((s) => s.id !== id) }));
    },
    [update],
  );

  const complete = React.useCallback(() => {
    update((prev) => ({ ...prev, completed: true, step: 'done' }));
  }, [update]);

  const reset = React.useCallback(() => {
    update(() => ({ ...DEFAULT_STATE }));
  }, [update]);

  // Attach the local choices to the signed-in account with the existing
  // library and preferences contracts. The result is explicit so the UI can
  // distinguish success, partial migration and a missing session.
  const migrateToAccount = React.useCallback(
    (extraSavedItems: Omit<SavedItem, 'savedAt'>[] = []) => {
      const savedItems = [...state.savedItems];
      for (const item of extraSavedItems) {
        if (!savedItems.some((saved) => saved.id === item.id)) {
          savedItems.push({ ...item, savedAt: new Date().toISOString() });
        }
      }
      return migrateOnboardingToAccount({ ...state, savedItems });
    },
    [state],
  );

  const value: OnboardingContextValue = {
    state,
    persisted,
    setStep,
    setIntention,
    toggleInterest,
    setInterests,
    setSelectedBook,
    saveItem,
    removeItem,
    complete,
    reset,
    migrateToAccount,
  };

  return <OnboardingContext.Provider value={value}>{children}</OnboardingContext.Provider>;
};

export function useOnboarding(): OnboardingContextValue {
  const ctx = React.useContext(OnboardingContext);
  if (!ctx) {
    throw new Error('useOnboarding must be used within an OnboardingProvider');
  }
  return ctx;
}