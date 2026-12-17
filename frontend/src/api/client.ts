import { Platform } from 'react-native';

import { tokenStore } from '../auth/tokenStore';
import { API_URL } from '../config';

const IS_WEB = Platform.OS === 'web';
/** No request may leave a spinner running forever. */
const REQUEST_TIMEOUT_MS = 30_000;

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    /** The API's `detail` when it is a message (not a validation error list). */
    public detail?: string,
  ) {
    super(message);
  }
}

/** Reads `{"detail": "..."}` from an error response, if that is what it holds. */
async function errorDetail(res: Response): Promise<string | undefined> {
  try {
    const body = (await res.json()) as { detail?: unknown };
    return typeof body.detail === 'string' ? body.detail : undefined;
  } catch {
    return undefined;
  }
}

function send(method: string, path: string, body?: unknown, accessToken?: string) {
  const headers: Record<string, string> = {};
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  // Web: auth rides in httpOnly cookies, and this header tells the API to use them. Other sites
  // can't add it without passing CORS, so it also guards against cross-site requests.
  if (IS_WEB) headers['X-Client'] = 'web';
  else if (accessToken) headers.Authorization = `Bearer ${accessToken}`;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);
  return fetch(`${API_URL}${path}`, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: IS_WEB ? 'include' : undefined,
    signal: controller.signal,
  }).finally(() => clearTimeout(timer));
}

let refreshing: Promise<boolean> | undefined;

/** Gets new tokens with the refresh token. Concurrent callers share one request. */
function refreshSession(): Promise<boolean> {
  refreshing ??= doRefresh().finally(() => {
    refreshing = undefined;
  });
  return refreshing;
}

async function doRefresh(): Promise<boolean> {
  const stored = await tokenStore.get();
  if (!IS_WEB && !stored) return false;

  const res = await send(
    'POST',
    '/auth/refresh',
    stored ? { refresh_token: stored.refresh_token } : undefined,
  );
  if (res.status === 401) {
    await tokenStore.clear();
    return false;
  }
  if (!res.ok) throw new ApiError(`POST /auth/refresh failed with ${res.status}`, res.status);

  const { tokens } = (await res.json()) as RefreshResponse;
  if (tokens) await tokenStore.set(tokens);
  return true;
}

type RequestOptions = {
  body?: unknown;
  /** Send the user's credentials, and refresh them once if the API says they've expired. */
  auth?: boolean;
};

async function request<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const { body, auth = false } = options;
  const accessToken = async () => (auth ? (await tokenStore.get())?.access_token : undefined);

  let res = await send(method, path, body, await accessToken());
  if (res.status === 401 && auth) {
    const refreshed = await refreshSession();
    // On web, another tab may have just refreshed the shared cookies, so retry either way.
    if (refreshed || IS_WEB) res = await send(method, path, body, await accessToken());
  }
  if (!res.ok) {
    throw new ApiError(
      `${method} ${path} failed with ${res.status}`,
      res.status,
      await errorDetail(res),
    );
  }
  return res.json() as Promise<T>;
}

export type User = {
  id: string;
  name: string;
  email: string;
  timezone: string;
  /** Premium users have no daily limit on updates. */
  is_premium: boolean;
  created_at: string;
};

export type Tokens = {
  access_token: string;
  refresh_token: string;
  token_type: 'bearer';
  /** Seconds until the access token expires. */
  expires_in: number;
};

export type LoginResponse = {
  /** Native only. null on web, where the tokens are httpOnly cookies. */
  tokens: Tokens | null;
  user: User;
  is_new_user: boolean;
};

type RefreshResponse = { tokens: Tokens | null };

export const loginWithGoogle = (idToken: string, timezone: string | null) =>
  request<LoginResponse>('POST', '/auth/google', { body: { id_token: idToken, timezone } });

export const getMe = () => request<User>('GET', '/auth/me', { auth: true });

/** Revokes the session on the server. Native passes its refresh token; web uses the cookie. */
export const logout = (refreshToken?: string) =>
  request<{ status: 'signed_out' }>('POST', '/auth/logout', {
    body: refreshToken ? { refresh_token: refreshToken } : undefined,
  });

/** Longest transcript the API accepts (backend MAX_TRANSCRIPT_CHARS). */
export const MAX_TRANSCRIPT_CHARS = 1_500;

/** 422 detail when the transcript isn't an eating update (backend NOT_EATING_UPDATE_DETAIL). */
const NOT_EATING_UPDATE_DETAIL = 'Not an eating update';

export const isNotEatingUpdate = (e: unknown) =>
  e instanceof ApiError && e.status === 422 && e.detail === NOT_EATING_UPDATE_DETAIL;

/** 429: the user has used all of today's updates. */
export const isDailyLimitReached = (e: unknown) => e instanceof ApiError && e.status === 429;

export type DailyUsage = {
  is_premium: boolean;
  /** Updates logged today, in the user's timezone. */
  used: number;
  /** Updates allowed per day; null for premium. */
  limit: number | null;
  /** The user's next local midnight, when `used` goes back to 0. */
  resets_at: string;
};

export const getDailyUsage = () => request<DailyUsage>('GET', '/v1/usage', { auth: true });

export type VoiceUpdateResponse = {
  id: string;
  status: 'received';
  created_at: string;
  /** Always true: a transcript that isn't an eating update is a 422 instead. */
  is_eating_update: boolean;
  eating_status: 'accepted' | null;
};

/** Sends a check-in. `timestamp` is when the user spoke, ISO-8601 with their UTC offset. */
export const postVoiceUpdate = (transcript: string, timestamp: string) =>
  request<VoiceUpdateResponse>('POST', '/v1/voice-update', {
    auth: true,
    body: { 'voice-transcript': transcript, timestamp },
  });

/** One food item eaten (one card on Analysis). */
export type FoodLogEntry = {
  id: string;
  /** As the user said it. */
  food: string;
  /** The amount exactly as the user said it: 2 "badi katori", 168 "g". */
  quantity: number;
  unit: string;
  /** Local time where it was eaten, with that place's UTC offset. */
  eaten_at: string;
  meal_type: string;
  calories: number;
  protein_g: number;
  carbs_g: number;
  fats_g: number;
  fibre_g: number;
};

export type DayLog = { date: string; foods: FoodLogEntry[] };

/** Foods eaten on `date` (YYYY-MM-DD), earliest first. */
export const getDay = (date: string) =>
  request<DayLog>('GET', `/v1/days/${date}`, { auth: true });

/** Days of `month` (YYYY-MM) with at least one food logged. */
export const getLoggedDates = (month: string) =>
  request<{ month: string; logged_dates: string[] }>(
    'GET',
    `/v1/days?month=${encodeURIComponent(month)}`,
    { auth: true },
  );
