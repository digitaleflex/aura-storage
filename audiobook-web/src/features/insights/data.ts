// PLACEHOLDER: mock data for AURA Insights (EPIC UX-05). To be replaced by API.

export interface TopCategory {
  label: string;
  minutes: number;
}

export interface InsightsMetrics {
  totalListeningMinutes: number;
  daysListened: number;
  finishedBooks: number;
  currentStreakDays: number;
  startedBooks: number;
  topCategories: TopCategory[];
  weeklyMinutes: number[]; // 7 values, oldest → newest
}

export const MOCK_INSIGHTS: InsightsMetrics = {
  totalListeningMinutes: 1240,
  daysListened: 18,
  finishedBooks: 3,
  currentStreakDays: 5,
  startedBooks: 7,
  topCategories: [
    { label: 'Développement', minutes: 420 },
    { label: 'Méditation', minutes: 310 },
    { label: 'Philosophie', minutes: 260 },
    { label: 'Contes', minutes: 150 },
    { label: 'Bien-être', minutes: 100 },
  ],
  weeklyMinutes: [45, 60, 0, 90, 30, 75, 50],
};

export const WEEKDAY_LABELS = ['Lun', 'Mar', 'Mer', 'Jeu', 'Ven', 'Sam', 'Dim'];
