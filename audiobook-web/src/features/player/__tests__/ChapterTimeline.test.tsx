import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { ChapterTimeline } from '../ChapterTimeline';

const chapters = [
  { id: 'c1', title: 'Ouverture', start: 0, duration: 120 },
  { id: 'c2', title: 'Le chemin', start: 120, duration: 180 },
  { id: 'c3', title: 'Retour', start: 300, duration: 60 },
];

describe('ChapterTimeline', () => {
  it('renders one accessible button per chapter', () => {
    render(
      <ChapterTimeline chapters={chapters} duration={360} position={0} onSelect={() => {}} />,
    );
    expect(screen.getByRole('button', { name: 'Ouverture, 0:00' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Le chemin, 2:00' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Retour, 5:00' })).toBeInTheDocument();
  });

  it('marks the chapter containing the position as current', () => {
    render(
      <ChapterTimeline chapters={chapters} duration={360} position={150} onSelect={() => {}} />,
    );
    expect(screen.getByRole('button', { name: 'Le chemin, 2:00' })).toHaveAttribute(
      'aria-current',
      'true',
    );
    expect(screen.getByRole('button', { name: 'Ouverture, 0:00' })).not.toHaveAttribute(
      'aria-current',
    );
  });

  it('selects a chapter with a click or the keyboard', async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    render(
      <ChapterTimeline chapters={chapters} duration={360} position={0} onSelect={onSelect} />,
    );
    await user.click(screen.getByRole('button', { name: 'Retour, 5:00' }));
    expect(onSelect).toHaveBeenCalledWith(2);

    screen.getByRole('button', { name: 'Ouverture, 0:00' }).focus();
    await user.keyboard('{Enter}');
    expect(onSelect).toHaveBeenCalledWith(0);
  });

  it('renders nothing without chapters', () => {
    const { container } = render(
      <ChapterTimeline chapters={[]} duration={0} position={0} onSelect={() => {}} />,
    );
    expect(container).toBeEmptyDOMElement();
  });
});
