import { deleteItem, getItem, setItem } from "./secureStorage";

const API_BASE_URL = process.env.EXPO_PUBLIC_API_BASE_URL ?? "";

const ACCESS_KEY = "teenpatti_access_token";
const REFRESH_KEY = "teenpatti_refresh_token";

export async function getTokens() {
  const [access, refresh] = await Promise.all([getItem(ACCESS_KEY), getItem(REFRESH_KEY)]);
  return { access, refresh };
}

export async function setTokens(access: string, refresh: string) {
  await Promise.all([setItem(ACCESS_KEY, access), setItem(REFRESH_KEY, refresh)]);
}

export async function clearTokens() {
  await Promise.all([deleteItem(ACCESS_KEY), deleteItem(REFRESH_KEY)]);
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

/** Called once, from AuthContext, so the client can bounce to the login
 * screen when a token refresh fails instead of looping 401s forever. */
let onAuthExpired: (() => void) | null = null;
export function setOnAuthExpired(cb: () => void) {
  onAuthExpired = cb;
}

async function refreshAccessToken(): Promise<string | null> {
  const { refresh } = await getTokens();
  if (!refresh) return null;

  const resp = await fetch(`${API_BASE_URL}/token/refresh/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh }),
  });
  if (!resp.ok) return null;

  const data = await resp.json();
  await setTokens(data.access, refresh);
  return data.access as string;
}

type RequestOptions = {
  method?: "GET" | "POST";
  body?: unknown;
  /** Skip attaching a bearer token (login endpoint only). */
  anonymous?: boolean;
};

/** Fetch wrapper: attaches the stored JWT, retries once via refresh on a
 * 401. On refresh failure, clears tokens and notifies AuthContext so it
 * can bounce to the login screen. */
export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, anonymous = false } = options;

  const doFetch = async (accessToken: string | null) => {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    if (accessToken) headers.Authorization = `Bearer ${accessToken}`;
    return fetch(`${API_BASE_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  };

  let accessToken: string | null = null;
  if (!anonymous) {
    accessToken = (await getTokens()).access;
  }

  let resp = await doFetch(accessToken);

  if (resp.status === 401 && !anonymous) {
    const newAccess = await refreshAccessToken();
    if (!newAccess) {
      await clearTokens();
      onAuthExpired?.();
      throw new ApiError(401, "Session expired");
    }
    resp = await doFetch(newAccess);
  }

  const text = await resp.text();
  const data = text ? JSON.parse(text) : null;

  if (!resp.ok) {
    throw new ApiError(resp.status, data?.detail ?? `Request failed (${resp.status})`);
  }
  return data as T;
}

export { API_BASE_URL };
