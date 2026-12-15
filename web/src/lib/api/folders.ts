import { request } from "./request";
import type { ListResponse } from "./types";

/** A logical folder owned by the signed-in human user (#61). */
export interface FolderItem {
  id: string;
  name: string;
  parent_id: string | null;
  created_at: number;
  /** Taille totale du dossier (octets), optionnelle selon l'endpoint appelé. */
  size_bytes?: number;
}

export interface FolderCreateInput {
  name: string;
  parent_id?: string | null;
}

export interface FolderPatchInput {
  name?: string;
  parent_id?: string | null;
}

export const foldersApi = {
  // --- Logical folders (human session only) ---
  /** One level of the caller's tree (root when `parentId` is omitted). */
  listFolders(parentId?: string): Promise<ListResponse<FolderItem>> {
    const path = parentId
      ? `/api/v1/folders?parent_id=${encodeURIComponent(parentId)}`
      : "/api/v1/folders";
    return request<ListResponse<FolderItem>>(path);
  },

  /** The caller's whole folder tree as a flat list, in a single request. */
  listAllFolders(): Promise<ListResponse<FolderItem>> {
    return request<ListResponse<FolderItem>>("/api/v1/folders?all=true");
  },

  getFolder(id: string): Promise<FolderItem> {
    return request<FolderItem>(`/api/v1/folders/${encodeURIComponent(id)}`);
  },

  createFolder(input: FolderCreateInput, csrf: string): Promise<FolderItem> {
    return request<FolderItem>("/api/v1/folders", {
      method: "POST",
      body: input,
      csrf,
    });
  },

  updateFolder(id: string, patch: FolderPatchInput, csrf: string): Promise<FolderItem> {
    return request<FolderItem>(`/api/v1/folders/${encodeURIComponent(id)}`, {
      method: "PATCH",
      body: patch,
      csrf,
    });
  },

  deleteFolder(id: string, csrf: string): Promise<{ id: string; status: string }> {
    return request<{ id: string; status: string }>(
      `/api/v1/folders/${encodeURIComponent(id)}`,
      { method: "DELETE", csrf },
    );
  },
};
