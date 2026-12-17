import { request } from "./request";

export interface AudioClassificationJob {
  id: string;
  object_id: string;
  space_id: string;
  status: "queued" | "processing" | "needs_review" | "accepted" | "rejected" | "failed";
  attempts: number;
  provider?: string | null;
  model?: string | null;
  confidence?: number | null;
  suggested_category?: string | null;
  suggested_themes: string[];
  suggested_language?: string | null;
  suggested_folder?: string | null;
  quality?: Record<string, unknown> | null;
  transcript_excerpt?: string | null;
  reason?: string | null;
  error?: string | null;
  reviewed_by?: string | null;
  reviewed_at?: number | null;
  created_at: number;
  updated_at: number;
  object?: { display_name?: string; content_type?: string; size_bytes?: number } | null;
  applied_tags?: boolean;
}

export interface AudioClassificationFeedbackRow {
  id: string | null;
  object_id: string | null;
  display_name: string;
  status: string;
  suggested_category: string;
  confidence: number;
  provider: string | null;
  reason: string | null;
}

export interface AudioClassificationFeedback {
  total: number;
  by_status: Record<string, number>;
  by_category: Record<string, number>;
  rejected: AudioClassificationFeedbackRow[];
  low_confidence: AudioClassificationFeedbackRow[];
  hint?: string;
}

export const audioClassificationsApi = {
  // --- Audio classification (bac à sable) ---
  listAudioClassifications(params?: { status?: string; limit?: number; offset?: number }): Promise<{ items: AudioClassificationJob[] }> {
    const q = new URLSearchParams();
    if (params?.status) q.set("status", params.status);
    if (params?.limit) q.set("limit", String(params.limit));
    if (params?.offset) q.set("offset", String(params.offset));
    const qs = q.toString();
    return request<{ items: AudioClassificationJob[] }>(`/api/v1/audio-classifications${qs ? `?${qs}` : ""}`);
  },

  enqueueAudioClassifications(objectIds: string[], csrf: string): Promise<{ enqueued: { object_id: string; job_id: string }[]; skipped: { id: string; reason: string }[] }> {
    return request("/api/v1/audio-classifications/enqueue", {
      method: "POST",
      body: { object_ids: objectIds },
      csrf,
    });
  },

  enqueueUnclassifiedAudioClassifications(limit: number, csrf: string): Promise<{ enqueued: { object_id: string; job_id: string }[]; count: number }> {
    return request("/api/v1/audio-classifications/enqueue-unclassified", {
      method: "POST",
      body: { limit },
      csrf,
    });
  },

  getAudioClassificationFeedback(limit = 500): Promise<AudioClassificationFeedback> {
    return request<AudioClassificationFeedback>(`/api/v1/audio-classifications/feedback?limit=${limit}`);
  },

  reviewAudioClassification(
    jobId: string,
    action: "accept" | "reject",
    csrf: string,
    correction?: { corrected_category?: string; corrected_themes?: string[]; corrected_folder?: string },
  ): Promise<AudioClassificationJob> {
    return request<AudioClassificationJob>(`/api/v1/audio-classifications/${encodeURIComponent(jobId)}/review`, {
      method: "POST",
      body: { action, ...(correction || {}) },
      csrf,
    });
  },
};
