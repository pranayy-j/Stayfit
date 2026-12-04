// EXPO_PUBLIC_* vars are inlined at build time. Set them in .env.
export const API_URL = process.env.EXPO_PUBLIC_API_URL ?? 'http://localhost:8000';

// The web client ID is what Google puts in the ID token's audience; the backend verifies it.
export const GOOGLE_WEB_CLIENT_ID = process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID;
export const GOOGLE_IOS_CLIENT_ID = process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID;

// Legal pages, opened from the sign-in fine print. Not set yet: the links show but do nothing.
export const TERMS_URL = process.env.EXPO_PUBLIC_TERMS_URL;
export const PRIVACY_URL = process.env.EXPO_PUBLIC_PRIVACY_URL;
