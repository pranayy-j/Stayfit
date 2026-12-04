import { useCallback, useRef, useState } from 'react';
import { useFocusEffect } from 'expo-router';

import { getDay, type FoodLogEntry } from '../api/client';

type Loaded = { key: string; status: 'ready'; foods: FoodLogEntry[] } | { key: string; status: 'error' };

export type DayLogState =
  | { status: 'loading' }
  | { status: 'error' }
  | { status: 'ready'; foods: FoodLogEntry[] };

/**
 * One day's foods. Shows placeholders when the day changes, refreshes quietly whenever the
 * tab comes into view (meals may have been added from Home), and supports pull-to-refresh.
 */
export function useDayLog(dateKey: string) {
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const latest = useRef(0);

  const fetchDay = useCallback(async () => {
    const id = ++latest.current;
    try {
      const { foods } = await getDay(dateKey);
      if (id === latest.current) setLoaded({ key: dateKey, status: 'ready', foods });
    } catch {
      // A quiet refresh that fails keeps what is already on screen.
      if (id === latest.current) {
        setLoaded((prev) => (prev?.key === dateKey && prev.status === 'ready' ? prev : { key: dateKey, status: 'error' }));
      }
    }
  }, [dateKey]);

  // Runs on focus, and again whenever the selected day changes while the tab is shown.
  useFocusEffect(
    useCallback(() => {
      fetchDay();
    }, [fetchDay]),
  );

  const refresh = useCallback(async () => {
    setRefreshing(true);
    await fetchDay();
    setRefreshing(false);
  }, [fetchDay]);

  const retry = useCallback(() => {
    setLoaded(null);
    fetchDay();
  }, [fetchDay]);

  // Anything loaded for another day doesn't count: show placeholders until this one arrives.
  const state: DayLogState =
    loaded?.key !== dateKey
      ? { status: 'loading' }
      : loaded.status === 'ready'
        ? { status: 'ready', foods: loaded.foods }
        : { status: 'error' };

  return { state, refreshing, refresh, retry };
}
