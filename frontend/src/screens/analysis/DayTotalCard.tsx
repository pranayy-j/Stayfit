import { StyleSheet, Text, View } from 'react-native';

import { formatKcal, type DayTotals, type Macro } from '../../analysis/dayTotals';
import { border, colors, em, fonts, radius, shadow } from '../../theme';

const MACROS: { key: Macro; name: string; letter: string; fill: string; text: string }[] = [
  { key: 'protein', name: 'Protein', letter: 'P', fill: colors.ink, text: colors.white },
  { key: 'carbs', name: 'Carbs', letter: 'C', fill: colors.yolk, text: colors.ink },
  { key: 'fat', name: 'Fat', letter: 'F', fill: colors.white, text: colors.ink },
];

type Props = { totals: DayTotals; isToday: boolean };

/** Green card: the day's kcal, the calorie split bar and grams per macro. Read-only. */
export function DayTotalCard({ totals, isToday }: Props) {
  const { count, kcal, grams, kcalFrom, percent } = totals;
  return (
    <View style={styles.card} accessibilityLabel="Combined macros for the day">
      <View style={styles.topRow}>
        <Text style={styles.caption}>{isToday ? "Today's total" : 'Day total'}</Text>
        <Text style={styles.count}>
          {count} {count === 1 ? 'meal' : 'meals'}
        </Text>
      </View>

      <View style={styles.kcalRow}>
        <Text style={styles.kcal}>{formatKcal(kcal)}</Text>
        <Text style={styles.kcalUnit}>kcal</Text>
      </View>

      {percent && (
        <View
          style={styles.bar}
          accessible
          accessibilityRole="image"
          accessibilityLabel={`Calories from protein ${percent.protein}%, carbs ${percent.carbs}%, fat ${percent.fat}%`}
        >
          {MACROS.filter((m) => kcalFrom[m.key] > 0).map((m, i) => (
            <View
              key={m.key}
              style={[
                styles.segment,
                { flexGrow: kcalFrom[m.key], backgroundColor: m.fill },
                i > 0 && styles.divider,
              ]}
            >
              <Text style={[styles.segmentLetter, { color: m.text }]}>{m.letter}</Text>
            </View>
          ))}
        </View>
      )}

      <View style={styles.boxes}>
        {MACROS.map((m) => (
          <View key={m.key} style={styles.box}>
            <View style={styles.boxName}>
              <View
                style={[
                  styles.swatch,
                  { backgroundColor: m.fill },
                  m.key !== 'protein' && styles.swatchOutlined,
                ]}
              />
              <Text style={styles.boxNameText}>{m.name}</Text>
            </View>
            <Text style={styles.grams}>{grams[m.key]} g</Text>
            <Text style={styles.share}>{percent ? percent[m.key] : 0}% of kcal</Text>
          </View>
        ))}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    marginTop: 16,
    backgroundColor: colors.green,
    borderWidth: border.thick,
    borderColor: colors.ink,
    borderRadius: 22,
    boxShadow: shadow.md,
    paddingVertical: 16,
    paddingHorizontal: 18,
    gap: 12,
  },
  topRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between' },
  caption: {
    fontFamily: fonts.bodyBold,
    fontSize: 12,
    letterSpacing: em(0.08, 12),
    textTransform: 'uppercase',
    color: colors.ink,
  },
  count: { fontFamily: fonts.bodySemi, fontSize: 13, color: colors.ink },
  kcalRow: { flexDirection: 'row', alignItems: 'baseline', gap: 6 },
  kcal: {
    fontFamily: fonts.display,
    fontSize: 46,
    lineHeight: 48,
    letterSpacing: em(-0.03, 46),
    color: colors.ink,
  },
  kcalUnit: { fontFamily: fonts.bodyBold, fontSize: 17, color: colors.ink },
  bar: {
    height: 24,
    flexDirection: 'row',
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: radius.pill,
    overflow: 'hidden',
    backgroundColor: colors.white,
  },
  segment: { flexBasis: 0, alignItems: 'center', justifyContent: 'center' },
  divider: { borderLeftWidth: border.base, borderLeftColor: colors.ink },
  segmentLetter: { fontFamily: fonts.bodyExtraBold, fontSize: 11 },
  boxes: { flexDirection: 'row', gap: 8 },
  box: {
    flex: 1,
    backgroundColor: colors.white,
    borderWidth: border.thin,
    borderColor: colors.ink,
    borderRadius: 14,
    paddingVertical: 8,
    paddingHorizontal: 10,
    gap: 2,
  },
  boxName: { flexDirection: 'row', alignItems: 'center', gap: 6 },
  swatch: { width: 10, height: 10, borderRadius: 3 },
  swatchOutlined: { borderWidth: 1.5, borderColor: colors.ink },
  boxNameText: { fontFamily: fonts.bodyBold, fontSize: 12, color: colors.ink },
  grams: { fontFamily: fonts.bodyExtraBold, fontSize: 20, color: colors.ink },
  share: { fontFamily: fonts.bodySemi, fontSize: 12, color: colors.inkMuted },
});
