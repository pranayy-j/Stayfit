import { useCallback, useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { useUser } from '../auth/SessionProvider';
import { initial } from '../auth/userName';
import { border, colors, em, fonts } from '../theme';
import { AccountMenu } from './AccountMenu';
import { LogoTile } from './Logo';

/** Matches TabScreen's top padding, so the menu opens just under the avatar. */
const HEADER_TOP = 22;
const AVATAR_SIZE = 40;
/** Height of the "Premium" line under the avatar, plus its gap. */
const PREMIUM_LABEL = 18;

/** Small logo + wordmark on the left; the user's initial on the right opens the account menu. */
export function AppHeader() {
  const user = useUser();
  const [menuOpen, setMenuOpen] = useState(false);
  const closeMenu = useCallback(() => setMenuOpen(false), []);

  return (
    <View style={styles.row}>
      <View style={styles.brand}>
        <LogoTile size="small" />
        <Text style={styles.wordmark}>Stayfit</Text>
      </View>
      <View style={styles.account}>
        <Pressable
          onPress={() => setMenuOpen(true)}
          hitSlop={4}
          accessibilityRole="button"
          accessibilityLabel={user.is_premium ? 'Account, premium' : 'Account'}
          accessibilityHint={`Signed in as ${user.email}. Opens sign out.`}
          style={({ pressed }) => [styles.avatar, pressed && styles.pressed]}
        >
          <Text style={styles.avatarText}>{initial(user)}</Text>
        </Pressable>
        {user.is_premium && (
          <Text style={styles.premium} accessible={false}>
            Premium
          </Text>
        )}
      </View>
      {menuOpen && (
        <AccountMenu
          anchorBottom={HEADER_TOP + AVATAR_SIZE + (user.is_premium ? PREMIUM_LABEL : 0)}
          onClose={closeMenu}
        />
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between' },
  brand: { flexDirection: 'row', alignItems: 'center', gap: 10 },
  wordmark: {
    fontFamily: fonts.display,
    fontSize: 22,
    letterSpacing: em(-0.02, 22),
    color: colors.ink,
  },
  account: { alignItems: 'center', gap: 2 },
  premium: {
    fontFamily: fonts.bodyBold,
    fontSize: 11,
    lineHeight: 16,
    letterSpacing: em(0.04, 11),
    textTransform: 'uppercase',
    color: colors.ink,
  },
  avatar: {
    width: AVATAR_SIZE,
    height: AVATAR_SIZE,
    borderRadius: AVATAR_SIZE / 2,
    borderWidth: border.base,
    borderColor: colors.ink,
    backgroundColor: colors.yolk,
    alignItems: 'center',
    justifyContent: 'center',
  },
  pressed: { opacity: 0.75 },
  avatarText: { fontFamily: fonts.bodyExtraBold, fontSize: 16, color: colors.ink },
});
