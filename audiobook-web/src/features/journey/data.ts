// PLACEHOLDER: mock data for AURA Journey (EPIC UX-05). To be replaced by API.

export interface Journey {
  slug: string;
  title: string;
  objective: string;
  description: string;
  category: string;
  bookIds: string[]; // ordered sequence
  bookTitles: string[];
  completedCount: number;
}

export const MOCK_JOURNEYS: Journey[] = [
  {
    slug: 'entrepreneuriat',
    title: 'Entrepreneuriat',
    objective: 'Comprendre les fondamentaux pour créer et faire grandir un projet.',
    description: 'Un parcours pour passer de l’idée à l’action, à votre rythme.',
    category: 'Carrière',
    bookIds: ['book-1', 'book-4', 'book-5'],
    bookTitles: ["L'Éveil intérieur", 'Penser autrement', 'Récits de voyage'],
    completedCount: 1,
  },
  {
    slug: 'finances',
    title: 'Finances personnelles',
    objective: 'Gagner en clarté sur l’argent et les habitudes.',
    description: 'Des repères simples pour mieux gérer son budget et épargner.',
    category: 'Vie pratique',
    bookIds: ['book-4', 'book-2'],
    bookTitles: ['Penser autrement', 'Silence et présence'],
    completedCount: 0,
  },
  {
    slug: 'leadership',
    title: 'Leadership',
    objective: 'Développer son influence et accompagner les autres.',
    description: 'Écoute, présence et communication au service du collectif.',
    category: 'Carrière',
    bookIds: ['book-1', 'book-2', 'book-4'],
    bookTitles: ["L'Éveil intérieur", 'Silence et présence', 'Penser autrement'],
    completedCount: 2,
  },
  {
    slug: 'communication',
    title: 'Communication',
    objective: 'Mieux s’exprimer et mieux écouter.',
    description: 'Des outils pour des échanges plus justes et plus calmes.',
    category: 'Relations',
    bookIds: ['book-2', 'book-3', 'book-5'],
    bookTitles: ['Silence et présence', 'Histoires du soir', 'Récits de voyage'],
    completedCount: 1,
  },
];
