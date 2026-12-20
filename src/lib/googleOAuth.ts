/**
 * Google redirects to the site root with `?code=...&state=...`, because an OAuth redirect
 * URI cannot contain the `#` this app routes with. Before React renders, move the result
 * out of the address bar (and history) and open the Google page, which finishes the
 * connection using the signed-in user's session.
 */
const STORAGE_KEY = "tickreply_google_oauth";

export type GoogleOAuthResult = { code: string; state: string } | { error: string };

export function captureGoogleOAuthReturn(): void {
  const params = new URLSearchParams(window.location.search);
  const state = params.get("state");
  const code = params.get("code");
  const error = params.get("error");
  if (!state || (!code && !error)) return;

  const result: GoogleOAuthResult = code ? { code, state } : { error: error as string };
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(result));
  window.history.replaceState(null, "", `${window.location.pathname}#/app/google`);
}

/** Returns the pending result once; codes are single use. */
export function takeGoogleOAuthResult(): GoogleOAuthResult | null {
  const raw = sessionStorage.getItem(STORAGE_KEY);
  sessionStorage.removeItem(STORAGE_KEY);
  return raw ? JSON.parse(raw) : null;
}
