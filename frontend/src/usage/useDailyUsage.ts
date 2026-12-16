import { useCallback, useEffect, useRef, useState } from 'react';
import { useFocusEffect } from 'expo-router';

import { getDailyUsage, type DailyUsage } from '../api/client';
import { useSession } from '../auth/SessionProvider';

/** setTimeout's ceiling (~24.8 days); longer delays would fire at once. */
const MAX_TIMER_MS = 2 ** 31 - 1;

/**
 * Today's updates against the daily limit. Loads whenever the screen comes into view, at the
 * user's midnight (when the count resets), and on `refresh()` after a submit. Keeps the
 * session's premium flag in step with the API.
 */
export function useDailyUsage() {
  const { setPremium } = useSession();
  const [usage, setUsage] = useState<DailyUsage | null>(null);
  const latest = useRef(0);

  const refresh = useCallback(async () => {
    const id = ++latest.current;
    try {
      const next = await getDailyUsage();
      if (id !== latest.current) return;
      setUsage(next);
      setPremium(next.is_premium);
    } catch {
      // Keep what is on screen; the count is a hint, and the API enforces the limit.
    }
  }, [setPremium]);

  useFocusEffect(
    useCallback(() => {
      refresh();
    }, [refresh]),
  );

  // Reload just after the user's midnight, so the count resets on screen too.
  const resetsAt = usage?.resets_at;
  useEffect(() => {
    if (!resetsAt) return;
    const delay = new Date(resetsAt).getTime() - Date.now() + 1_000;
    const timer = setTimeout(refresh, Math.min(Math.max(delay, 0), MAX_TIMER_MS));
    return () => clearTimeout(timer);
  }, [resetsAt, refresh]);

  return { usage, refresh };
}
