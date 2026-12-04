import { Pressable, StyleSheet, Text, View } from 'react-native';
import type { BottomTabBarProps } from 'expo-router/js-tabs';

import { border, colors, fonts, radius } from '../theme';

const BAR_HEIGHT = 78;

/**
 * Custom bottom bar: icon above label, the active icon inside a green pill.
 * Labels come from each screen's `title`, icons from `tabBarIcon`.
 */
export function TabBar({ state, descriptors, emitter, navigateToTab, insets }: BottomTabBarProps) {
  return (
    <View
      role="tablist"
      style={[styles.bar, { height: BAR_HEIGHT + insets.bottom, paddingBottom: insets.bottom }]}
    >
      {state.routes.map((route, index) => {
        const focused = index === state.index;
        const { options } = descriptors[route.key];
        const label = options.title ?? route.name;

        const onPress = () => {
          const event = emitter.emit({ type: 'tabPress', target: route.key, canPreventDefault: true });
          if (!focused && !event.defaultPrevented) navigateToTab(route.key);
        };

        return (
          <Pressable
            key={route.key}
            role="tab"
            accessibilityState={{ selected: focused }}
            accessibilityLabel={label}
            onPress={onPress}
            style={styles.tab}
          >
            <View style={[styles.iconSlot, focused && styles.activePill]}>
              {options.tabBarIcon?.({ focused, color: colors.ink, size: 20 })}
            </View>
            <Text style={[styles.label, focused ? styles.labelActive : styles.labelInactive]}>
              {label}
            </Text>
          </Pressable>
        );
      })}
    </View>
  );
}

const styles = StyleSheet.create({
  bar: {
    flexDirection: 'row',
    backgroundColor: colors.white,
    borderTopWidth: border.base,
    borderTopColor: colors.ink,
  },
  tab: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 4 },
  iconSlot: {
    width: 58,
    height: 32,
    alignItems: 'center',
    justifyContent: 'center',
    borderRadius: radius.pill,
  },
  activePill: {
    backgroundColor: colors.green,
    borderWidth: border.thin,
    borderColor: colors.ink,
  },
  label: { fontSize: 13 },
  labelActive: { fontFamily: fonts.bodyBold, color: colors.ink },
  labelInactive: { fontFamily: fonts.bodySemi, color: colors.inkMuted },
});
