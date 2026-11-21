// A private team token is entered at runtime, never bundled or persisted in storage.
let accessToken = "";
const API_BASE_URL = (import.meta.env.VITE_API_URL ?? "").replace(/\/+$/, "");

export function setAccessToken(token: string): void { accessToken = token.trim(); }
export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path.startsWith("/") ? path : `/${path}`}`;
}
export function apiFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  return fetch(apiUrl(path), { ...init, headers, signal: init.signal ?? AbortSignal.timeout(120_000) });
}
export async function apiError(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (typeof data.detail === "string") return data.detail;
  } catch { /* A proxy error may not have a JSON body. */ }
  return `Request failed (HTTP ${response.status})`;
}
