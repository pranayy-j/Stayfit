import type { User } from '../api/client';

/** First word of the Google profile name, or null if there is none. */
export function firstName(user: User): string | null {
  return user.name.trim().split(/\s+/)[0] || null;
}

/** Upper-case first letter of the name (or email) for the avatar. */
export function initial(user: User): string {
  return (user.name.trim() || user.email).charAt(0).toUpperCase();
}
