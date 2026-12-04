import { StyleSheet, View } from 'react-native';
import Svg, { Path } from 'react-native-svg';

import { border, colors, radius, shadow } from '../theme';

type LeafProps = { size: number; strokeWidth?: number };

/** The leaf mark: green leaf, black outline and midrib. */
export function LeafMark({ size, strokeWidth = 4.5 }: LeafProps) {
  return (
    <Svg width={size} height={size} viewBox="0 0 64 64">
      <Path
        d="M12 52 C12 26 28 12 54 10 C54 36 38 52 12 52 Z"
        fill={colors.green}
        stroke={colors.ink}
        strokeWidth={strokeWidth}
        strokeLinejoin="round"
      />
      <Path
        d="M12 52 L38 26"
        fill="none"
        stroke={colors.ink}
        strokeWidth={strokeWidth}
        strokeLinecap="round"
      />
    </Svg>
  );
}

/** Yolk tile with the leaf. `large` on sign-in, `small` in headers. */
export function LogoTile({ size }: { size: 'small' | 'large' }) {
  const large = size === 'large';
  return (
    <View
      style={[styles.tile, large ? styles.large : styles.small]}
      accessible={large}
      accessibilityRole={large ? 'image' : undefined}
      accessibilityLabel={large ? 'Stayfit logo' : undefined}
    >
      {large ? <LeafMark size={78} /> : <LeafMark size={24} strokeWidth={5} />}
    </View>
  );
}

const styles = StyleSheet.create({
  tile: {
    backgroundColor: colors.yolk,
    borderColor: colors.ink,
    alignItems: 'center',
    justifyContent: 'center',
  },
  large: {
    width: 124,
    height: 124,
    borderWidth: border.logo,
    borderRadius: radius.logoLarge,
    boxShadow: shadow.lg,
  },
  small: {
    width: 38,
    height: 38,
    borderWidth: border.base,
    borderRadius: radius.logoSmall,
  },
});
