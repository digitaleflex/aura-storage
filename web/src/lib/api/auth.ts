import { request } from "./request";

export interface LoginResponse {
  csrf_token: string;
}

/**
 * Mirrors `SERVICE_SCOPES` in api/authz.py: machine identities are data-plane
 * principals and may never hold platform administration capabilities.
 */
export const SERVICE_SCOPES = [
  "objects:read",
  "objects:write",
  "objects:delete",
] as const;

/** Principal metadata returned by GET /api/v1/me. */
export interface SessionInfo {
  id: string;
  /** "user" (human session) or "service" (machine identity). */
  kind: string;
  /** Display name: username for a person, identity name for a service. */
  name?: string | null;
  /** Role for humans: "user" | "operator" | "admin"; null for services. */
  role: string | null;
  space_id: string | null;
  application_id: string | null;
  scopes: string[];
  /**
   * CSRF token for the current session (additive field of GET /api/v1/me).
   * Present for human sessions, `null` for machine identities. Used to
   * re-hydrate the in-memory CSRF token after a reload/new tab.
   */
  csrf_token: string | null;
  /** Master mode expiry (epoch seconds) while active on this session, else null. */
  master_until?: number | null;
}

/** True when a role may read the administration console (`admin:read`). */
export function hasAdminAccess(role: string | null | undefined): boolean {
  return role === "operator" || role === "admin";
}

/** True when a machine identity scope list contains `scope`. */
export function hasScope(
  scopes: readonly string[] | null | undefined,
  scope: string,
): boolean {
  return scopes?.includes(scope) ?? false;
}

export const authApi = {
  login(username: string, password: string): Promise<LoginResponse> {
    return request<LoginResponse>("/api/v1/login", {
      method: "POST",
      body: { username, password },
    });
  },

  logout(csrf: string): Promise<{ status: string }> {
    return request<{ status: string }>("/api/v1/logout", {
      method: "POST",
      csrf,
    });
  },

  me(): Promise<SessionInfo> {
    return request<SessionInfo>("/api/v1/me");
  },

  /** Enter master mode by re-entering the password (objects:purge). */
  enableMasterMode(password: string, csrf: string): Promise<{ master_until: number }> {
    return request<{ master_until: number }>("/api/v1/me/master-mode", {
      method: "POST",
      csrf,
      body: { password },
    });
  },

  disableMasterMode(csrf: string): Promise<{ master_until: null }> {
    return request<{ master_until: null }>("/api/v1/me/master-mode", {
      method: "DELETE",
      csrf,
    });
  },
};
