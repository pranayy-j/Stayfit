import { useEffect, useMemo, useState } from 'react';
import {
  Animated,
  Modal,
  PanResponder,
  Pressable,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { getLoggedDates } from '../../api/client';
import { ChevronIcon } from '../../components/icons';
import { border, colors, em, fonts, radius, shadow } from '../../theme';
import {
  addMonths,
  compareMonths,
  dayKey,
  dayName,
  monthGrid,
  monthOf,
  monthParam,
  monthTitle,
  type Month,
} from '../../utils/dates';

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const CLOSE_DRAG = 100;

type Props = {
  selected: string;
  today: string;
  /** Earliest month that can be shown (the user's sign-up month). */
  firstMonth: Month;
  onSelect: (key: string) => void;
  onClose: () => void;
};

/** Bottom sheet for picking a day. Render it only while open. */
export function CalendarSheet({ selected, today, firstMonth, onSelect, onClose }: Props) {
  const insets = useSafeAreaInsets();
  const [shown, setShown] = useState<Month>(() => monthOf(selected));
  const loggedDates = useLoggedDates(shown);
  const slide = useSheetSlide(onClose);

  const thisMonth = monthOf(today);
  const canGoBack = compareMonths(shown, firstMonth) > 0;
  const canGoForward = compareMonths(shown, thisMonth) < 0;

  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose} statusBarTranslucent>
      <Pressable
        style={styles.backdrop}
        onPress={onClose}
        accessibilityRole="button"
        accessibilityLabel="Close calendar"
      />
      <Animated.View
        {...slide.handlers}
        accessibilityViewIsModal
        accessibilityLabel="Pick a day"
        style={[
          styles.sheet,
          { paddingBottom: 26 + insets.bottom, transform: [{ translateY: slide.offset }] },
        ]}
      >
        <View style={styles.header}>
          <MonthButton
            direction="left"
            enabled={canGoBack}
            onPress={() => setShown(addMonths(shown, -1))}
          />
          <Text style={styles.monthTitle}>{monthTitle(shown)}</Text>
          <MonthButton
            direction="right"
            enabled={canGoForward}
            onPress={() => setShown(addMonths(shown, 1))}
          />
        </View>

        <View style={styles.row}>
          {WEEKDAYS.map((d) => (
            <Text key={d} style={[styles.cell, styles.weekday]}>
              {d}
            </Text>
          ))}
        </View>

        <View style={styles.row}>
          {monthGrid(shown).map((day, i) =>
            day === null ? (
              <View key={`pad-${i}`} style={styles.cell} />
            ) : (
              <DayButton
                key={day}
                label={dayName(shown, day)}
                day={day}
                dateKey={dayKey(shown, day)}
                today={today}
                selected={selected}
                logged={loggedDates.has(dayKey(shown, day))}
                onPress={onSelect}
              />
            ),
          )}
        </View>

        <View style={styles.footer}>
          <View style={styles.legend}>
            <View style={styles.legendDot} />
            <Text style={styles.legendText}>Meals logged</Text>
          </View>
          <Pressable
            onPress={() => onSelect(today)}
            accessibilityRole="button"
            style={({ pressed }) => [styles.todayButton, pressed && styles.pressed]}
          >
            <Text style={styles.todayText}>Today</Text>
          </Pressable>
        </View>
      </Animated.View>
    </Modal>
  );
}

function MonthButton({
  direction,
  enabled,
  onPress,
}: {
  direction: 'left' | 'right';
  enabled: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      onPress={onPress}
      disabled={!enabled}
      accessibilityRole="button"
      accessibilityLabel={direction === 'left' ? 'Previous month' : 'Next month'}
      accessibilityState={{ disabled: !enabled }}
      style={[styles.monthButton, !enabled && styles.faded]}
    >
      <ChevronIcon direction={direction} />
    </Pressable>
  );
}

type DayButtonProps = {
  day: number;
  dateKey: string;
  label: string;
  today: string;
  selected: string;
  logged: boolean;
  onPress: (key: string) => void;
};

function DayButton({ day, dateKey, label, today, selected, logged, onPress }: DayButtonProps) {
  const isFuture = dateKey > today;
  const isSelected = dateKey === selected;
  const isToday = dateKey === today;
  const spoken = [label, logged && 'meals logged', isToday && 'today'].filter(Boolean).join(', ');

  return (
    <View style={styles.cell}>
      <Pressable
        onPress={() => onPress(dateKey)}
        disabled={isFuture}
        accessibilityRole="button"
        accessibilityLabel={spoken}
        accessibilityState={{ disabled: isFuture, selected: isSelected }}
        style={[styles.day, isToday && styles.today, isSelected && styles.selected]}
      >
        <Text
          style={[
            styles.dayText,
            isFuture && styles.futureText,
            isSelected && styles.selectedText,
          ]}
        >
          {day}
        </Text>
        {logged && <View style={styles.dot} />}
      </Pressable>
    </View>
  );
}

/** Logged dates for the shown month; months already fetched while open are kept. */
function useLoggedDates(month: Month): Set<string> {
  const [byMonth, setByMonth] = useState<Record<string, string[]>>({});
  const key = monthParam(month);

  useEffect(() => {
    if (byMonth[key]) return;
    let active = true;
    getLoggedDates(key)
      .then(({ logged_dates }) => active && setByMonth((m) => ({ ...m, [key]: logged_dates })))
      .catch(() => {}); // dots are a hint; the calendar still works without them
    return () => {
      active = false;
    };
  }, [key, byMonth]);

  return new Set(byMonth[key] ?? []);
}

/** Slides the sheet up on open; dragging it down far enough closes it. `onClose` must be stable. */
function useSheetSlide(onClose: () => void) {
  const [offset] = useState(() => new Animated.Value(600));

  useEffect(() => {
    Animated.spring(offset, { toValue: 0, bounciness: 0, useNativeDriver: true }).start();
  }, [offset]);

  const responder = useMemo(
    () =>
      PanResponder.create({
      onMoveShouldSetPanResponder: (_, g) => g.dy > 8 && Math.abs(g.dy) > Math.abs(g.dx),
      onPanResponderMove: (_, g) => offset.setValue(Math.max(0, g.dy)),
      onPanResponderRelease: (_, g) => {
          if (g.dy > CLOSE_DRAG) onClose();
          else Animated.spring(offset, { toValue: 0, bounciness: 0, useNativeDriver: true }).start();
        },
      }),
    [offset, onClose],
  );

  return { offset, handlers: responder.panHandlers };
}

const styles = StyleSheet.create({
  backdrop: { ...StyleSheet.absoluteFill, backgroundColor: colors.backdrop },
  sheet: {
    position: 'absolute',
    left: 0,
    right: 0,
    bottom: 0,
    backgroundColor: colors.card,
    borderTopWidth: border.thick,
    borderColor: colors.ink,
    borderTopLeftRadius: radius.card,
    borderTopRightRadius: radius.card,
    paddingTop: 18,
    paddingHorizontal: 20,
    gap: 14,
  },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  monthButton: {
    width: 44,
    height: 44,
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: 12,
    backgroundColor: colors.white,
    alignItems: 'center',
    justifyContent: 'center',
  },
  faded: { opacity: 0.35 },
  monthTitle: {
    fontFamily: fonts.display,
    fontSize: 22,
    letterSpacing: em(-0.02, 22),
    color: colors.ink,
  },
  row: { flexDirection: 'row', flexWrap: 'wrap', rowGap: 4 },
  cell: { width: `${100 / 7}%`, alignItems: 'center', justifyContent: 'center' },
  weekday: { fontFamily: fonts.bodyBold, fontSize: 12, color: colors.inkSoft, textAlign: 'center' },
  day: {
    width: 44,
    height: 44,
    borderRadius: 22,
    borderWidth: border.base,
    borderColor: 'transparent',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 1,
  },
  today: { backgroundColor: colors.yolk, borderColor: colors.ink },
  selected: { backgroundColor: colors.green, borderColor: colors.ink },
  dayText: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink },
  selectedText: { fontFamily: fonts.bodyExtraBold },
  futureText: { fontFamily: fonts.bodySemi, color: colors.future },
  dot: { width: 5, height: 5, borderRadius: 2.5, backgroundColor: colors.ink },
  footer: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 12 },
  legend: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  legendDot: { width: 6, height: 6, borderRadius: 3, backgroundColor: colors.ink },
  legendText: { fontFamily: fonts.bodySemi, fontSize: 13, color: colors.inkSoft },
  todayButton: {
    height: 44,
    paddingHorizontal: 18,
    justifyContent: 'center',
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: 14,
    backgroundColor: colors.yolk,
    boxShadow: shadow.xs,
  },
  pressed: { boxShadow: shadow.pressed, transform: [{ translateX: 1 }, { translateY: 1 }] },
  todayText: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink },
});
