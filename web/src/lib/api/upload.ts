/** Failure kinds the transfer engine reacts to. */
export type UploadFailureKind =
  | "network"
  | "expired"
  | "rejected"
  /** Corps tronqué côté S3 (`IncompleteBody`) : rejouable tel quel. */
  | "incomplete"
  | "aborted";

/** Error raised by the presigned PUT transport, classified for retry logic. */
export class PresignedUploadError extends Error {
  readonly kind: UploadFailureKind;
  readonly status: number;

  constructor(kind: UploadFailureKind, status: number, message: string) {
    super(message);
    this.name = "PresignedUploadError";
    this.kind = kind;
    this.status = status;
  }
}

export interface PutOptions {
  /** Signed headers the API returned for this intent (Content-Type). */
  headers?: Record<string, string>;
  /** Real byte progress, available because XHR exposes upload progress. */
  onProgress?: (loaded: number, total: number) => void;
  signal?: AbortSignal;
  /**
   * Idle deadline, rearmed on every upload progress event (default 120 s).
   * This is *not* a total transfer deadline: a slow link that keeps sending
   * bytes must never be cut just because it has been uploading for a while.
   */
  timeoutMs?: number;
}

/**
 * Code d'erreur S3 porté par le corps d'une réponse non-2xx.
 *
 * SeaweedFS répond en XML (`<Error><Code>IncompleteBody</Code>…`) ; les
 * passerelles S3-compatibles peuvent répondre en JSON (`{"Code":"…"}`). Le
 * parsing est purement textuel : aucun accès réseau, aucune URL journalisée.
 */
export function s3ErrorCode(body: string): string | null {
  if (!body) return null;
  const xml = /<Code>\s*([^<]+?)\s*<\/Code>/i.exec(body);
  if (xml?.[1]) return xml[1].trim();
  const json = /"Code"\s*:\s*"([^"]+)"/i.exec(body);
  if (json?.[1]) return json[1].trim();
  return null;
}

/**
 * PUT file bytes to the short-lived URL issued by the upload intent.
 *
 * Uses XMLHttpRequest (not fetch) because only XHR exposes *upload* progress,
 * and supports real cancellation through the caller's AbortSignal. The URL is a
 * bearer capability: it is never logged here, only passed to XHR.
 */
export function putToPresignedUrl(
  url: string,
  file: Blob,
  options: PutOptions = {},
): Promise<void> {
  return new Promise<void>((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    let settled = false;
    const idleMs = options.timeoutMs ?? 120_000;
    let idleTimer: ReturnType<typeof setTimeout> | undefined;
    const armIdleTimer = () => {
      if (idleTimer !== undefined) clearTimeout(idleTimer);
      idleTimer = setTimeout(() => {
        // Fail before abort(): abort() fires `onabort`, and only the first
        // terminal event is allowed to settle the promise.
        fail(new PresignedUploadError("network", xhr.status || 0, "Délai dépassé."));
        xhr.abort();
      }, idleMs);
    };
    const cleanup = () => {
      if (idleTimer !== undefined) clearTimeout(idleTimer);
      options.signal?.removeEventListener("abort", onAbort);
    };
    const settle = (fn: () => void) => {
      if (settled) return;
      settled = true;
      cleanup();
      fn();
    };
    const fail = (err: Error) => settle(() => reject(err));

    const onAbort = () => {
      xhr.abort();
      fail(new PresignedUploadError("aborted", 0, "Transfert annulé."));
    };
    if (options.signal) {
      if (options.signal.aborted) {
        onAbort();
        return;
      }
      options.signal.addEventListener("abort", onAbort, { once: true });
    }

    xhr.open("PUT", url, true);
    // XHR's own `timeout` is a *total* deadline and would kill a slow but
    // progressing part (a 16 MiB part at 600 kbit/s takes ~224 s). Use a
    // rearmed idle timer instead: only a silent transfer loses its slot.
    xhr.timeout = 0;
    for (const [name, value] of Object.entries(options.headers ?? {})) {
      xhr.setRequestHeader(name, value);
    }
    xhr.upload.onprogress = (event) => {
      armIdleTimer();
      const total = event.lengthComputable ? event.total : file.size;
      options.onProgress?.(event.loaded, total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        options.onProgress?.(file.size, file.size);
        settle(() => resolve());
        return;
      }
      // 403 on a presigned PUT classically means the signature/URL expired.
      // SeaweedFS >= PR #10186 answers a truncated PUT body with HTTP 400 and
      // `IncompleteBody` (its pinned 4.48 answered 500): surface it as its own
      // kind so the engine retries the part instead of declaring it fatal.
      const code = s3ErrorCode(xhr.responseText ?? "");
      const kind: UploadFailureKind =
        xhr.status === 403
          ? "expired"
          : code === "IncompleteBody"
            ? "incomplete"
            : "rejected";
      fail(
        new PresignedUploadError(
          kind,
          xhr.status,
          code === "IncompleteBody"
            ? "Corps d'envoi incomplet, nouvelle tentative."
            : `Dépôt refusé (HTTP ${xhr.status}).`,
        ),
      );
    };
    xhr.onerror = () =>
      fail(new PresignedUploadError("network", xhr.status || 0, "Réseau interrompu."));
    xhr.ontimeout = () =>
      fail(new PresignedUploadError("network", xhr.status || 0, "Délai dépassé."));
    xhr.onabort = () =>
      fail(new PresignedUploadError("aborted", 0, "Transfert annulé."));

    try {
      armIdleTimer();
      xhr.send(file);
    } catch (err) {
      fail(
        err instanceof Error
          ? err
          : new PresignedUploadError("network", 0, "Envoi impossible."),
      );
    }
  });
}
