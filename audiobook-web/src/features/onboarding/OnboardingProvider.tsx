import React from 'react';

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
  setStep: (step: OnboardingStep) => void;
  setIntention: (intention: Intention | null) => void;
  toggleInterest: (interest: string) => void;
  setInterests: (interests: string[]) => void;
  setSelectedBook: (id: string | null) => void;
  saveItem: (item: Omit<SavedItem, 'savedAt'>) => void;
  removeItem: (id: string) => void;
  complete: () => void;
  reset: () => void;
  migrateToAccount: () => Promise<void>;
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

function readState(): OnboardingState {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_STATE };
    const parsed = JSON.parse(raw) as Partial<OnboardingState>;
    return { ...DEFAULT_STATE, ...parsed };
  } catch {
    return { ...DEFAULT_STATE };
  }
}

function writeState(state: OnboardingState): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state));
  } catch {
    // ignore storage errors
  }
}

const OnboardingContext = React.createContext<OnboardingContextValue | undefined>(undefined);

export const OnboardingProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [state, setState] = React.useState<OnboardingState>(() => readState());

  const update = React.useCallback((next: OnboardingState) => {
    setState(next);
    writeState(next);
  }, []);

  const setStep = React.useCallback(
    (step: OnboardingStep) => update({ ...state, step }),
    [state, update],
  );

  const setIntention = React.useCallback(
    (intention: Intention | null) => update({ ...state, intention }),
    [state, update],
  );

  const setInterests = React.useCallback(
    (interests: string[]) => update({ ...state, interests }),
    [state, update],
  );

  const toggleInterest = React.useCallback(
    (interest: string) => {
      const exists = state.interests.includes(interest);
      let next: string[];
      if (exists) {
        next = state.interests.filter((i) => i !== interest);
      } else {
        if (state.interests.length >= 5) return;
        next = [...state.interests, interest];
      }
      update({ ...state, interests: next });
    },
    [state, update],
  );

  const setSelectedBook = React.useCallback(
    (id: string | null) => update({ ...state, selectedBookId: id }),
    [state, update],
  );

  const saveItem = React.useCallback(
    (item: Omit<SavedItem, 'savedAt'>) => {
      if (state.savedItems.some((s) => s.id === item.id)) return;
      const next: SavedItem = { ...item, savedAt: new Date().toISOString() };
      update({ ...state, savedItems: [...state.savedItems, next] });
    },
    [state, update],
  );

  const removeItem = React.useCallback(
    (id: string) => {
      update({ ...state, savedItems: state.savedItems.filter((s) => s.id !== id) });
    },
    [state, update],
  );

  const complete = React.useCallback(() => {
    update({ ...state, completed: true, step: 'done' });
  }, [state, update]);

  const reset = React.useCallback(() => {
    update({ ...DEFAULT_STATE });
  }, [update]);

  const migrateToAccount = React.useCallback(async () => {
    // Placeholder for API integration: send savedItems + choices to backend after signup.
    // TODO: implement real migration call to Audiobooks API.
    await Promise.resolve();
  }, []);

  const value: OnboardingContextValue = {
    state,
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