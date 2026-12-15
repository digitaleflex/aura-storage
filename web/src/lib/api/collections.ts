import { request } from "./request";
import type { ObjectItem } from "./objects";
import type { ListResponse } from "./types";

export interface CollectionItem {
  id: string;
  slug: string;
  title: string;
  description: string;
  published_at: number | null;
  published: boolean;
  item_count: number;
  created_at: number;
  updated_at: number;
}

export interface CollectionDetail extends CollectionItem {
  items: ObjectItem[];
}

export const collectionsApi = {
  // --- Packs (human only) ---
  listCollections(): Promise<ListResponse<CollectionItem>> {
    return request<ListResponse<CollectionItem>>("/api/v1/collections");
  },

  getCollection(id: string): Promise<CollectionDetail> {
    return request<CollectionDetail>(
      `/api/v1/collections/${encodeURIComponent(id)}`,
    );
  },

  createCollection(
    input: { slug: string; title: string; description?: string },
    csrf: string,
  ): Promise<CollectionItem> {
    return request<CollectionItem>("/api/v1/collections", {
      method: "POST", body: input, csrf,
    });
  },

  updateCollection(
    id: string,
    input: { title?: string; description?: string; published?: boolean },
    csrf: string,
  ): Promise<CollectionItem> {
    return request<CollectionItem>(
      `/api/v1/collections/${encodeURIComponent(id)}`,
      { method: "PATCH", body: input, csrf },
    );
  },

  setCollectionItems(
    id: string,
    objectIds: string[],
    csrf: string,
  ): Promise<CollectionItem> {
    return request<CollectionItem>(
      `/api/v1/collections/${encodeURIComponent(id)}/items`,
      { method: "PUT", body: { object_ids: objectIds }, csrf },
    );
  },

  deleteCollection(
    id: string,
    csrf: string,
  ): Promise<{ id: string; deleted: boolean }> {
    return request<{ id: string; deleted: boolean }>(
      `/api/v1/collections/${encodeURIComponent(id)}`,
      { method: "DELETE", csrf },
    );
  },
};
