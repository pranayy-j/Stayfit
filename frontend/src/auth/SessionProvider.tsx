import { createContext, use, useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';

import type { User } from '../api/client';
import { restoreSession, signInWithGoogleIdToken, signOut as endSession } from './session';

type SessionValue = {
  /** The signed-in user, or null when signed out. */
  user: User | null;
  /** True until the saved session has been checked at app start. */
  restoring: boolean;
  signIn: (idToken: string) => Promise<void>;
  signOut: () => Promise<void>;
  /** Updates the signed-in user's premium status when the API reports a change. */
  setPremium: (isPremium: boolean) => void;
};

const SessionContext = createContext<SessionValue | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [restoring, setRestoring] = useState(true);

  useEffect(() => {
    restoreSession()
      .then(setUser)
      .finally(() => setRestoring(false));
  }, []);

  const signIn = useCallback(async (idToken: string) => {
    setUser(await signInWithGoogleIdToken(idToken));
  }, []);

  const signOut = useCallback(async () => {
    await endSession();
    setUser(null);
  }, []);

  const setPremium = useCallback((isPremium: boolean) => {
    setUser((prev) => (prev && prev.is_premium !== isPremium ? { ...prev, is_premium: isPremium } : prev));
  }, []);

  const value = useMemo(
    () => ({ user, restoring, signIn, signOut, setPremium }),
    [user, restoring, signIn, signOut, setPremium],
  );
  return <SessionContext value={value}>{children}</SessionContext>;
}

export function useSession(): SessionValue {
  const value = use(SessionContext);
  if (!value) throw new Error('useSession must be used inside <SessionProvider>');
  return value;
}

/** The signed-in user. Only for screens behind the signed-in guard. */
export function useUser(): User {
  const { user } = useSession();
  if (!user) throw new Error('useUser called while signed out');
  return user;
}
