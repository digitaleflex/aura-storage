// AURA Moments view model.
//
// Notes are now persisted by the audiobook backend (AURA Mind). This module
// only maps API rows to the shape the presentation components expect; it no
// longer holds mock content.

import type { NoteItem } from '../../services/moments';

export interface Note {
  id: string;
  bookId: string;
  bookTitle: string;
  author: string;
  chapterTitle?: string;
  timestampSeconds?: number;
  text: string;
  createdAt: string;
  tags?: string[];
}

export function noteFromApi(item: NoteItem): Note {
  return {
    id: item.id,
    bookId: item.edition_id,
    bookTitle: item.work_title || item.edition_title || 'Livre',
    author: '',
    chapterTitle: item.chapter_title ?? undefined,
    timestampSeconds:
      item.position_ms > 0 ? Math.floor(item.position_ms / 1000) : undefined,
    text: item.body,
    createdAt: item.created_at,
    tags: item.tags,
  };
}

export function bookTitleForEdition(item: NoteItem): string {
  return item.work_title || item.edition_title || 'Livre';
}
