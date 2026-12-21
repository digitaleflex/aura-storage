// Real dashboard data service for AURA Insights.
// Fetches from /api/v1/stats (listening stats) and falls back to mock data.

import { api } from './api';

export interface ListeningStats {
  started: number;
  completed: number;
  in_progress: number;
  last_listened_at: string | null;
  applied_events: number;
  editions: number;
}

export interface DashboardData {
  totalListeningMinutes: number;
  daysListened: number;
  finishedBooks: number;
  currentStreakDays: number;
  weeklyMinutes: number[];
  topCategories: { label: string; minutes: number }[];
  isReal: boolean;
}

const MOCK_DATA: DashboardData = {
  totalListeningMinutes: 0,
  daysListened: 0,
  finishedBooks: 0,
  currentStreakDays: 0,
  weeklyMinutes: [0, 0, 0, 0, 0, 0, 0],
  topCategories: [],
  isReal: false,
};

export async function fetchDashboardData(): Promise<DashboardData> {
  try {
    const stats = await api.get('/api/v1/stats' as any) as ListeningStats;
    return {
      totalListeningMinutes: 0, // not available from stats endpoint yet
      daysListened: stats.editions || 0,
      finishedBooks: stats.completed || 0,
      currentStreakDays: 0,
      weeklyMinutes: [0, 0, 0, 0, 0, 0, 0],
      topCategories: [],
      isReal: true,
    };
  } catch {
    return MOCK_DATA;
  }
}