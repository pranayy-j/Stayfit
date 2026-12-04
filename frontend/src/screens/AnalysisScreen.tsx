import { useCallback, useState } from 'react';
import { Pressable, RefreshControl, ScrollView, StyleSheet, Text, View } from 'react-native';

import { dayTotals } from '../analysis/dayTotals';
import { useDayLog } from '../analysis/useDayLog';
import { useUser } from '../auth/SessionProvider';
import { CalendarIcon } from '../components/icons';
import { TabScreen } from '../components/TabScreen';
import { border, colors, em, fonts, shadow } from '../theme';
import { dayLine, shortDate, todayKey } from '../utils/dates';
import { CalendarSheet } from './analysis/CalendarSheet';
import { DayError, DayPlaceholder, NoMeals } from './analysis/DayStates';
import { DayTotalCard } from './analysis/DayTotalCard';
import { FoodCard } from './analysis/FoodCard';

/** One day at a time: total kcal and macros, then each food eaten. Opens on today. */
export default function AnalysisScreen() {
  const user = useUser();
  const today = todayKey();
  const [selected, setSelected] = useState(today);
  const [calendarOpen, setCalendarOpen] = useState(false);
  const { state, refreshing, refresh, retry } = useDayLog(selected);
  const closeCalendar = useCallback(() => setCalendarOpen(false), []);

  const signedUp = new Date(user.created_at);
  const firstMonth = { year: signedUp.getFullYear(), month: signedUp.getMonth() };

  return (
    <TabScreen>
      <ScrollView
        showsVerticalScrollIndicator={false}
        contentContainerStyle={styles.content}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={refresh} tintColor={colors.ink} />
        }
      >
        <View style={styles.titleRow}>
          <View style={styles.titleText}>
            <Text style={styles.title} accessibilityRole="header">
              Analysis
            </Text>
            <Text style={styles.dateLine}>{dayLine(selected, today)}</Text>
          </View>
          <Pressable
            onPress={() => setCalendarOpen(true)}
            accessibilityRole="button"
            accessibilityLabel="Pick a day to view"
            style={({ pressed }) => [styles.calendarButton, pressed && styles.pressed]}
          >
            <CalendarIcon />
            <Text style={styles.calendarButtonText}>{shortDate(selected)}</Text>
          </Pressable>
        </View>

        {state.status === 'loading' && <DayPlaceholder />}
        {state.status === 'error' && <DayError onRetry={retry} />}
        {state.status === 'ready' && (
          <>
            <DayTotalCard totals={dayTotals(state.foods)} isToday={selected === today} />
            <Text style={styles.mealsLabel}>Meals</Text>
            {state.foods.length === 0 ? (
              <NoMeals />
            ) : (
              <View style={styles.list}>
                {state.foods.map((food) => (
                  <FoodCard key={food.id} food={food} />
                ))}
              </View>
            )}
          </>
        )}
      </ScrollView>

      {calendarOpen && (
        <CalendarSheet
          selected={selected}
          today={today}
          firstMonth={firstMonth}
          onSelect={(key) => {
            setSelected(key);
            setCalendarOpen(false);
          }}
          onClose={closeCalendar}
        />
      )}
    </TabScreen>
  );
}

const styles = StyleSheet.create({
  content: { paddingBottom: 20 },
  titleRow: {
    marginTop: 18,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 12,
  },
  titleText: { gap: 2, flexShrink: 1 },
  title: {
    fontFamily: fonts.display,
    fontSize: 36,
    lineHeight: 38,
    letterSpacing: em(-0.03, 36),
    color: colors.ink,
  },
  dateLine: { fontFamily: fonts.bodySemi, fontSize: 15, color: colors.inkSoft },
  calendarButton: {
    height: 46,
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    paddingHorizontal: 14,
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: 14,
    backgroundColor: colors.white,
    boxShadow: shadow.xs,
  },
  pressed: { boxShadow: shadow.pressed, transform: [{ translateX: 1 }, { translateY: 1 }] },
  calendarButtonText: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink },
  mealsLabel: {
    marginTop: 22,
    marginBottom: 10,
    fontFamily: fonts.bodyBold,
    fontSize: 13,
    letterSpacing: em(0.08, 13),
    textTransform: 'uppercase',
    color: colors.ink,
  },
  list: { gap: 10 },
});
