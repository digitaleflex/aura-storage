// PLACEHOLDER: mock discovery data — to be replaced by real API integration.
// All entries are clearly marked as placeholder and must not be treated as production content.

export interface DiscoveryBook {
  id: string;
  title: string;
  author: string;
  coverImage?: string;
  duration: string;
  theme?: string;
  ambiance?: string;
}

export interface DiscoveryCollection {
  slug: string;
  title: string;
  description: string;
  coverImage?: string;
  bookIds: string[];
}

export interface ResumeItem {
  id: string;
  title: string;
  author: string;
  coverImage?: string;
  progressPercent: number;
  remainingTime: string;
}

export const MOCK_BOOKS: DiscoveryBook[] = [
  { id: 'book-1', title: "L'Éveil intérieur", author: 'Marie Laurent', coverImage: 'https://picsum.photos/seed/aura-d1/300/450', duration: '8 h 12', theme: 'Développement', ambiance: 'discover' },
  { id: 'book-2', title: 'Silence et présence', author: 'Jean Moreau', coverImage: 'https://picsum.photos/seed/aura-d2/300/450', duration: '5 h 40', theme: 'Méditation', ambiance: 'relax' },
  { id: 'book-3', title: 'Histoires du soir', author: 'Claire Dubois', coverImage: 'https://picsum.photos/seed/aura-d3/300/450', duration: '6 h 05', theme: 'Contes', ambiance: 'night' },
  { id: 'book-4', title: 'Penser autrement', author: 'Lucas Martin', coverImage: 'https://picsum.photos/seed/aura-d4/300/450', duration: '7 h 30', theme: 'Philosophie', ambiance: 'learn' },
  { id: 'book-5', title: 'Récits de voyage', author: 'Sophie Bernard', coverImage: 'https://picsum.photos/seed/aura-d5/300/450', duration: '9 h 15', theme: 'Aventure', ambiance: 'discover' },
  { id: 'book-6', title: 'Le calme en soi', author: 'Nadia Petit', coverImage: 'https://picsum.photos/seed/aura-d6/300/450', duration: '4 h 20', theme: 'Bien-être', ambiance: 'relax' },
];

export const MOCK_COLLECTIONS: DiscoveryCollection[] = [
  {
    slug: 'nouveautes',
    title: 'Nouveautés',
    description: 'Les dernières arrivées dans le catalogue AURA.',
    coverImage: 'https://picsum.photos/seed/aura-col1/600/400',
    bookIds: ['book-1', 'book-5'],
  },
  {
    slug: 'se-detendre',
    title: 'Pour se détendre',
    description: 'Des écoutes apaisantes pour souffler.',
    coverImage: 'https://picsum.photos/seed/aura-col2/600/400',
    bookIds: ['book-2', 'book-6'],
  },
  {
    slug: 'apprendre',
    title: 'Pour apprendre',
    description: 'Des idées et des savoirs à emporter.',
    coverImage: 'https://picsum.photos/seed/aura-col3/600/400',
    bookIds: ['book-4'],
  },
  {
    slug: 'soir',
    title: 'Histoires du soir',
    description: 'Des récits pour terminer la journée.',
    coverImage: 'https://picsum.photos/seed/aura-col4/600/400',
    bookIds: ['book-3'],
  },
];

export const MOCK_RECOMMENDATIONS = [
  {
    id: 'book-1',
    title: "L'Éveil intérieur",
    author: 'Marie Laurent',
    coverImage: 'https://picsum.photos/seed/aura-rec1/300/450',
    duration: '8 h 12',
    reason: 'Nous vous proposons ce livre parce que vous aimez explorer de nouveaux horizons.',
  },
  {
    id: 'book-2',
    title: 'Silence et présence',
    author: 'Jean Moreau',
    coverImage: 'https://picsum.photos/seed/aura-rec2/300/450',
    duration: '5 h 40',
    reason: 'Nous vous proposons ce livre parce qu’il favorise la détente et la réflexion.',
  },
  {
    id: 'book-3',
    title: 'Histoires du soir',
    author: 'Claire Dubois',
    coverImage: 'https://picsum.photos/seed/aura-rec3/300/450',
    duration: '6 h 05',
    reason: 'Nous vous proposons ce livre parce qu’il se prête à une écoute nocturne apaisante.',
  },
];

// PLACEHOLDER: mock "resume listening" state.
export const MOCK_RESUME: ResumeItem = {
  id: 'book-1',
  title: "L'Éveil intérieur",
  author: 'Marie Laurent',
  coverImage: 'https://picsum.photos/seed/aura-d1/300/450',
  progressPercent: 35,
  remainingTime: '5 h 20 restantes',
};

export const DISCOVERY_THEMES = ['Développement', 'Méditation', 'Contes', 'Philosophie', 'Aventure', 'Bien-être'];
export const DISCOVERY_DURATIONS = ['< 5 h', '5–8 h', '> 8 h'];
export const DISCOVERY_AMBIANCES = ['Découvrir', 'Apprendre', 'Se détendre', 'Nuit'];