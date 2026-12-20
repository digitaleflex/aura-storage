// PLACEHOLDER: mock data for AURA Moments (EPIC UX-05). To be replaced by API.
// Clearly marked as placeholder; not production content.

export interface Note {
  id: string;
  bookId: string;
  bookTitle: string;
  author: string;
  chapterTitle?: string;
  timestampSeconds?: number;
  text: string;
  createdAt: string; // ISO date
  tags?: string[];
}

export const MOCK_NOTES: Note[] = [
  {
    id: 'note-1',
    bookId: 'book-1',
    bookTitle: "L'Éveil intérieur",
    author: 'Marie Laurent',
    chapterTitle: 'Chapitre 2 — L’écoute',
    timestampSeconds: 2400,
    text: 'Le silence n’est pas l’absence de bruit, mais la présence à soi.',
    createdAt: '2026-12-10T18:30:00Z',
    tags: ['citation'],
  },
  {
    id: 'note-2',
    bookId: 'book-2',
    bookTitle: 'Silence et présence',
    author: 'Jean Moreau',
    chapterTitle: 'Chapitre 1 — Respirer',
    timestampSeconds: 480,
    text: 'Respirer lentement change la qualité de l’attention.',
    createdAt: '2026-12-12T09:15:00Z',
  },
  {
    id: 'note-3',
    bookId: 'book-1',
    bookTitle: "L'Éveil intérieur",
    author: 'Marie Laurent',
    text: 'Idée à creuser : méditation quotidienne de 5 minutes.',
    createdAt: '2026-12-15T20:00:00Z',
    tags: ['idée'],
  },
  {
    id: 'note-4',
    bookId: 'book-4',
    bookTitle: 'Penser autrement',
    author: 'Lucas Martin',
    chapterTitle: 'Introduction',
    timestampSeconds: 120,
    text: '« La pensée est un outil, pas une identité. »',
    createdAt: '2026-12-18T14:45:00Z',
    tags: ['citation'],
  },
];

export const NOTE_BOOK_FILTERS = [
  { id: 'all', label: 'Tous' },
  { id: 'book-1', label: "L'Éveil intérieur" },
  { id: 'book-2', label: 'Silence et présence' },
  { id: 'book-4', label: 'Penser autrement' },
];
