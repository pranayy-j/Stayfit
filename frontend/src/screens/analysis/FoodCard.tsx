import { StyleSheet, Text, View } from 'react-native';

import { formatKcal, formatQuantity } from '../../analysis/dayTotals';
import type { FoodLogEntry } from '../../api/client';
import { ClockIcon } from '../../components/icons';
import { border, colors, fonts, radius } from '../../theme';
import { clockTime } from '../../utils/dates';

/** One food item: name, kcal, time and amount, and P / C / F grams. Not tappable yet. */
export function FoodCard({ food }: { food: FoodLogEntry }) {
  return (
    <View style={styles.card}>
      <View style={styles.topRow}>
        <Text style={styles.name}>{capitalise(food.food)}</Text>
        <Text style={styles.kcal}>{formatKcal(food.calories)} kcal</Text>
      </View>
      <View style={styles.bottomRow}>
        <View style={styles.when}>
          <ClockIcon />
          <Text style={styles.whenText} numberOfLines={1}>
            {clockTime(food.eaten_at)} · {formatQuantity(food)}
          </Text>
        </View>
        <View style={styles.tags}>
          <Text style={[styles.tag, styles.tagP]}>P {Math.round(food.protein_g)}g</Text>
          <Text style={[styles.tag, styles.tagOutlined, styles.tagC]}>
            C {Math.round(food.carbs_g)}g
          </Text>
          <Text style={[styles.tag, styles.tagOutlined]}>F {Math.round(food.fats_g)}g</Text>
        </View>
      </View>
    </View>
  );
}

const capitalise = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.white,
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: radius.input,
    paddingVertical: 11,
    paddingHorizontal: 14,
    gap: 7,
  },
  topRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', gap: 10 },
  name: { flex: 1, fontFamily: fonts.bodyBold, fontSize: 16, lineHeight: 20, color: colors.ink },
  kcal: { fontFamily: fonts.bodyExtraBold, fontSize: 15, color: colors.ink },
  bottomRow: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8 },
  when: { flexDirection: 'row', alignItems: 'center', gap: 5, flexShrink: 1 },
  whenText: { fontFamily: fonts.bodySemi, fontSize: 13, color: colors.inkSoft, flexShrink: 1 },
  tags: { flexDirection: 'row', gap: 6 },
  tag: {
    fontFamily: fonts.bodyBold,
    fontSize: 12,
    paddingVertical: 3,
    paddingHorizontal: 8,
    borderRadius: radius.pill,
    overflow: 'hidden',
    color: colors.ink,
  },
  tagP: { backgroundColor: colors.ink, color: colors.white },
  tagOutlined: {
    paddingVertical: 1.5,
    paddingHorizontal: 6.5,
    borderWidth: 1.5,
    borderColor: colors.ink,
    backgroundColor: colors.white,
  },
  tagC: { backgroundColor: colors.yolk },
});
