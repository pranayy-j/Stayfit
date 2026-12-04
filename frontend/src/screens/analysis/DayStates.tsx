import { Pressable, StyleSheet, Text, View } from 'react-native';

import { border, colors, fonts, radius, shadow } from '../../theme';

/** Grey blocks in the shape of the total card and a few food cards while a day loads. */
export function DayPlaceholder() {
  return (
    <View accessibilityLabel="Loading this day" accessibilityState={{ busy: true }}>
      <View style={[styles.block, styles.cardBlock]} />
      <View style={[styles.block, styles.labelBlock]} />
      <View style={styles.list}>
        {[0, 1, 2].map((i) => (
          <View key={i} style={[styles.block, styles.rowBlock]} />
        ))}
      </View>
    </View>
  );
}

export function DayError({ onRetry }: { onRetry: () => void }) {
  return (
    <View style={styles.error} accessibilityLiveRegion="polite">
      <Text style={styles.errorText}>Couldn&apos;t load this day.</Text>
      <Pressable
        onPress={onRetry}
        accessibilityRole="button"
        style={({ pressed }) => [styles.retry, pressed && styles.pressed]}
      >
        <Text style={styles.retryText}>Retry</Text>
      </Pressable>
    </View>
  );
}

export function NoMeals() {
  return (
    <View style={styles.empty}>
      <Text style={styles.emptyText}>No meals logged on this day.</Text>
    </View>
  );
}

const styles = StyleSheet.create({
  block: { backgroundColor: colors.disabled },
  cardBlock: { marginTop: 16, height: 226, borderRadius: 22 },
  labelBlock: { marginTop: 22, marginBottom: 10, width: 64, height: 14, borderRadius: 4 },
  list: { gap: 10 },
  rowBlock: { height: 66, borderRadius: radius.input },
  error: { marginTop: 40, alignItems: 'center', gap: 14 },
  errorText: { fontFamily: fonts.bodySemi, fontSize: 15, color: colors.inkSoft },
  retry: {
    height: 44,
    paddingHorizontal: 22,
    justifyContent: 'center',
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: 14,
    backgroundColor: colors.white,
    boxShadow: shadow.xs,
  },
  pressed: { boxShadow: shadow.pressed, transform: [{ translateX: 1 }, { translateY: 1 }] },
  retryText: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink },
  empty: {
    borderWidth: border.base,
    borderStyle: 'dashed',
    borderColor: colors.ink,
    borderRadius: radius.input,
    paddingVertical: 22,
    paddingHorizontal: 16,
    alignItems: 'center',
  },
  emptyText: { fontFamily: fonts.bodySemi, fontSize: 15, color: colors.inkSoft, textAlign: 'center' },
});
