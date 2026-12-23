import { catalogAuthorNames, catalogTitle, fetchCatalogEdition } from './catalog';
import { csrfHeaders } from '../../../services/csrf';

export type PreviewStatus =
  | 'loading'
  | 'ready'
  | 'unauthorized'
  | 'denied'
  | 'expired'
  | 'unavailable'
  | 'error';

export interface PreviewState {
  status: PreviewStatus;
  editionId?: string;
  trackId?: string;
  title?: string;
  author?: string;
  src?: string;
  expiresAt?: string;
  reasonCode?: string;
  message?: string;
}

// Copy for the reason codes produced by audiobook/domain.py::decide_access.
// Unknown codes are still shown to the user, without inventing an explanation.
const ACCESS_REASON_LABELS: Record<string, string> = {
  TERRITORY_RESTRICTED: 'Ce titre n’est pas disponible dans votre territoire.',
  NO_ACTIVE_RIGHTS: 'Ce titre n’est pas encore disponible à l’écoute.',
  NO_ACTIVE_ENTITLEMENT: 'Un abonnement ou un achat est nécessaire pour ce titre.',
  NO_ACTIVE_SUBSCRIPTION: 'Un abonnement actif est nécessaire pour ce titre.',
  ASSET_UNAVAILABLE: 'Le média de ce titre n’est pas encore disponible.',
  DEVICE_NOT_AUTHORIZED: 'Cet appareil n’est pas autorisé.',
  EDITION_NOT_PUBLISHED: 'Ce titre n’est plus publié.',
  ACCESS_MODEL_UNSUPPORTED: 'Ce mode d’accès n’est pas pris en charge.',
  ACTION_UNSUPPORTED: 'Ce type d’accès n’est pas pris en charge.',
};

function accessMessage(reasonCode?: string): string {
  const label = reasonCode ? ACCESS_REASON_LABELS[reasonCode] : undefined;
  return label
    ? `Accès à l’aperçu refusé : ${label}`
    : 'Accès à l’aperçu refusé.';
}

async function readErrorCode(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as {
      code?: string;
      reason_code?: string;
      detail?: { code?: string };
    };
    return String(body.code ?? body.reason_code ?? body.detail?.code ?? '');
  } catch {
    return '';
  }
}

function unauthorized(title: string, author: string, editionId: string): PreviewState {
  return {
    status: 'unauthorized',
    title,
    author,
    editionId,
    message:
      'L’aperçu audio nécessite une connexion à votre compte AURA Audiobooks. Aucun aperçu anonyme n’est exposé par le backend.',
  };
}

function denied(
  reasonCode: string,
  title: string,
  author: string,
  editionId: string,
): PreviewState {
  return {
    status: 'denied',
    title,
    author,
    editionId,
    reasonCode,
    message: accessMessage(reasonCode),
  };
}

/**
 * Resolve an authorised preview source for one edition.
 *
 * Order is the one mandated by the product:
 *  1. read the public catalogue to find a playable track;
 *  2. ask the backend for an access decision (`action=preview`);
 *  3. only after an explicit ALLOW, request a short-lived track URL.
 *
 * There is no anonymous preview endpoint in the backend: both
 * `/api/v1/access/{edition_id}` and the track URL route depend on
 * `get_principal`, which requires a signed-in listener. When the session is
 * missing the UI therefore says so instead of playing an invented source.
 */
export async function loadPreview(
  editionId: string,
  signal?: AbortSignal,
): Promise<PreviewState> {
  const detail = await fetchCatalogEdition(editionId, signal);
  const title = catalogTitle(detail) || 'Aperçu audio';
  const author = catalogAuthorNames(detail);

  if (!detail) {
    return {
      status: 'unavailable',
      editionId,
      title,
      author,
      message: 'Cette édition n’est pas disponible au catalogue.',
    };
  }

  const track = (detail.tracks ?? []).find((item) => item.status === 'ready');
  if (!track) {
    return {
      status: 'unavailable',
      editionId,
      title,
      author,
      message: 'Aucune piste audio n’est disponible pour un aperçu.',
    };
  }

  const accessResponse = await fetch(
    `/api/v1/access/${encodeURIComponent(editionId)}?action=preview`,
    {
      credentials: 'include',
      headers: { Accept: 'application/json' },
      signal,
    },
  );

  if (accessResponse.status === 401) {
    return unauthorized(title, author, editionId);
  }
  if (!accessResponse.ok) {
    return {
      status: 'error',
      editionId,
      title,
      author,
      reasonCode: await readErrorCode(accessResponse),
      message: 'Impossible de vérifier vos droits d’accès pour le moment.',
    };
  }

  const decision = (await accessResponse.json()) as {
    allowed?: boolean;
    reason_code?: string;
    expires_at?: string | null;
  };

  if (!decision.allowed) {
    return denied(decision.reason_code ?? '', title, author, editionId);
  }

  const urlResponse = await fetch(
    `/api/v1/playback/editions/${encodeURIComponent(editionId)}/tracks/${encodeURIComponent(track.id)}/url`,
    {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...csrfHeaders() },
      signal,
    },
  );

  if (urlResponse.status === 401) {
    return unauthorized(title, author, editionId);
  }
  if (!urlResponse.ok) {
    const reasonCode = await readErrorCode(urlResponse);
    if (urlResponse.status === 403) {
      return denied(reasonCode, title, author, editionId);
    }
    if (urlResponse.status === 404 || urlResponse.status === 409) {
      return {
        status: 'unavailable',
        editionId,
        trackId: track.id,
        title,
        author,
        reasonCode,
        message: 'Cette piste n’est pas encore disponible à l’écoute.',
      };
    }
    return {
      status: 'error',
      editionId,
      trackId: track.id,
      title,
      author,
      reasonCode,
      message: 'Impossible d’obtenir la source audio de l’aperçu.',
    };
  }

  const issued = (await urlResponse.json()) as {
    url?: string;
    expires_at?: string;
  };

  if (!issued.url) {
    return {
      status: 'error',
      editionId,
      trackId: track.id,
      title,
      author,
      message: 'Le serveur n’a pas fourni de source audio pour cet aperçu.',
    };
  }

  if (issued.expires_at && Date.parse(issued.expires_at) <= Date.now()) {
    return {
      status: 'expired',
      editionId,
      trackId: track.id,
      title,
      author,
      expiresAt: issued.expires_at,
      message: 'L’aperçu a expiré. Rechargez-le pour continuer.',
    };
  }

  return {
    status: 'ready',
    editionId,
    trackId: track.id,
    title,
    author,
    src: issued.url,
    expiresAt: issued.expires_at,
  };
}
