// The Audiobooks backend uses a double-submit CSRF cookie in addition to the
// HttpOnly session cookie (see audiobook/deps.py::get_principal and
// audiobook/auth.py::require_csrf). Any state-changing request made with cookie
// authentication must echo the readable cookie value in `X-CSRF-Token`.
//
// The cookie name is configurable server-side (`AUDIOBOOK_CSRF_COOKIE_NAME`,
// default `audiobook_csrf`). The frontend has no public endpoint that exposes
// that setting (the payment page injects it server-side), so the documented
// default is used here. If a deployment renames it, the request fails with a
// normal 403 CSRF_INVALID which the UI reports instead of pretending success.

const CSRF_COOKIE_NAME = 'audiobook_csrf';

export function readCookie(name: string): string {
  if (typeof document === 'undefined') return '';
  const prefix = `${name}=`;
  for (const part of document.cookie.split(';')) {
    const value = part.trim();
    if (value.startsWith(prefix)) {
      return decodeURIComponent(value.slice(prefix.length));
    }
  }
  return '';
}

export function csrfHeaders(): Record<string, string> {
  const token = readCookie(CSRF_COOKIE_NAME);
  return token ? { 'X-CSRF-Token': token } : {};
}
