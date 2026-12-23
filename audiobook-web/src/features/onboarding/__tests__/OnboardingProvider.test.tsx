import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { OnboardingProvider, useOnboarding } from '../OnboardingProvider';

const Probe: React.FC = () => {
  const { persisted, setIntention } = useOnboarding();
  return (
    <div>
      <p>{persisted ? 'persisté' : 'non persisté'}</p>
      <button type="button" onClick={() => setIntention('discover')}>
        Choisir
      </button>
    </div>
  );
};

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear();
});

describe('OnboardingProvider', () => {
  it('surfaces a localStorage write failure instead of promising persistence', async () => {
    const user = userEvent.setup();
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('quota exceeded');
    });

    render(
      <OnboardingProvider>
        <Probe />
      </OnboardingProvider>,
    );

    await user.click(screen.getByRole('button', { name: 'Choisir' }));
    expect(screen.getByText('non persisté')).toBeInTheDocument();
  });
});
