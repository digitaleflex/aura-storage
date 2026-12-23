// PLACEHOLDER: données mock pour le développement frontend (EPIC UX-04).
// À remplacer par les appels API Audiobooks.

export interface Chapter {
  id: string;
  title: string;
  start: number; // secondes depuis le début du livre
  duration: number; // secondes
}

export interface Book {
  id: string;
  slug: string;
  title: string;
  author: string;
  coverImage: string;
  duration: number; // secondes
  chapters: Chapter[];
  audioUrl?: string;
  favorite?: boolean;
  downloaded?: boolean;
  progress?: number; // secondes écoutées
  finished?: boolean;
}

export const MOCK_BOOKS: Book[] = [
  {
    id: 'book-1',
    slug: 'eveil-interieur',
    title: "L'Éveil intérieur",
    author: 'Marie Laurent',
    coverImage: 'https://picsum.photos/seed/aura-b1/400/600',
    duration: 8 * 3600 + 12 * 60,
    audioUrl: undefined,
    favorite: true,
    downloaded: true,
    progress: 2 * 3600 + 15 * 60,
    finished: false,
    chapters: [
      { id: 'c1', title: 'Introduction', start: 0, duration: 600 },
      { id: 'c2', title: 'Chapitre 1 — Le silence', start: 600, duration: 1800 },
      { id: 'c3', title: 'Chapitre 2 — L’écoute', start: 2400, duration: 2100 },
      { id: 'c4', title: 'Chapitre 3 — La présence', start: 4500, duration: 1900 },
    ],
  },
  {
    id: 'book-2',
    slug: 'silence-et-presence',
    title: 'Silence et présence',
    author: 'Jean Moreau',
    coverImage: 'https://picsum.photos/seed/aura-b2/400/600',
    duration: 5 * 3600 + 40 * 60,
    audioUrl: undefined,
    favorite: false,
    downloaded: false,
    progress: 45 * 60,
    finished: false,
    chapters: [
      { id: 'c1', title: 'Préface', start: 0, duration: 480 },
      { id: 'c2', title: 'Chapitre 1 — Respirer', start: 480, duration: 1500 },
      { id: 'c3', title: 'Chapitre 2 — Observer', start: 1980, duration: 1620 },
    ],
  },
  {
    id: 'book-3',
    slug: 'histoires-du-soir',
    title: 'Histoires du soir',
    author: 'Claire Dubois',
    coverImage: 'https://picsum.photos/seed/aura-b3/400/600',
    duration: 3 * 3600 + 20 * 60,
    audioUrl: undefined,
    favorite: true,
    downloaded: true,
    progress: 3 * 3600 + 20 * 60,
    finished: true,
    chapters: [
      { id: 'c1', title: 'Histoire 1', start: 0, duration: 3600 },
      { id: 'c2', title: 'Histoire 2', start: 3600, duration: 3600 },
      { id: 'c3', title: 'Histoire 3', start: 7200, duration: 4800 },
    ],
  },
];

export function findBookBySlug(slug: string): Book | undefined {
  return MOCK_BOOKS.find((b) => b.slug === slug);
}

export function findBookById(id: string): Book | undefined {
  return MOCK_BOOKS.find((b) => b.id === id);
}