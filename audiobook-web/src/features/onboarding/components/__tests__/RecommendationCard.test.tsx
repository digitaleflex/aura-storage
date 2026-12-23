import React from 'react';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { RecommendationCard } from '../RecommendationCard';

const book = {
  id: 'ed-1',
  title: 'Les Voix de la Nuit',
  author: 'Awa Diallo',
  reason: 'Vous aimez cet auteur',
};

describe('RecommendationCard', () => {
  it('selects with the keyboard and never mixes selection with dismissal', async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const onDismiss = vi.fn();
    render(
      <RecommendationCard
        book={book}
        onSelect={onSelect}
        onDismiss={onDismiss}
      />,
    );

    // The dismiss button is a sibling of the selection button: a click on it
    // must not select the card.
    const dismiss = screen.getByRole('button', { name: 'Moins de ce type : Les Voix de la Nuit' });
    await user.click(dismiss);
    expect(onDismiss).toHaveBeenCalledWith(book);
    expect(onSelect).not.toHaveBeenCalled();

    const select = screen.getByRole('button', { name: 'Les Voix de la Nuit' });
    select.focus();
    await user.keyboard('{Enter}');
    expect(onSelect).toHaveBeenCalledWith('ed-1');

    await user.keyboard(' ');
    expect(onSelect).toHaveBeenCalledTimes(2);
  });
});
