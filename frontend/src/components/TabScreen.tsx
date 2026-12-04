import type { ReactNode } from 'react';
import { StyleSheet } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { colors, spacing } from '../theme';
import { AppHeader } from './AppHeader';

/** Pale-green page with the app header, used by every tab. The tab bar handles the bottom inset. */
export function TabScreen({ children }: { children: ReactNode }) {
  return (
    <SafeAreaView edges={['top']} style={styles.safe}>
      <AppHeader />
      {children}
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  safe: {
    flex: 1,
    backgroundColor: colors.greenPale,
    paddingTop: 22,
    paddingHorizontal: spacing.screenX,
    paddingBottom: 18,
  },
});
