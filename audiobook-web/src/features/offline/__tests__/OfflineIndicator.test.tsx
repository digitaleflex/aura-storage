import { render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it } from 'vitest';
import { OfflineIndicator } from '../components/OfflineIndicator';

function setOnline(value: boolean) {
  Object.defineProperty(window.navigator, 'onLine', { configurable: true, value });
}

afterEach(() => {
  setOnline(true);
  localStorage.clear();
});

describe('OfflineIndicator', () => {
  it('is hidden while online', () => {
    setOnline(true);
    const { container } = render(<OfflineIndicator />);
    expect(container).toBeEmptyDOMElement();
  });

  it('summarises the offline library while offline', () => {
    setOnline(false);
    localStorage.setItem(
      'aura-offline-downloads',
      JSON.stringify([
        { bookId: 'book-1', url: 'https://example.test/1.mp3', downloadedAt: '2026-01-01T00:00:00.000Z' },
      ]),
    );

    render(<OfflineIndicator />);

    expect(screen.getByRole('status')).toHaveTextContent('Mode hors ligne');
    expect(screen.getByRole('status')).toHaveTextContent('1 livre disponible');
  });
});
