import { useState } from 'react';
import { Modal, Pressable, StyleSheet, Text, View } from 'react-native';
import { useSafeAreaInsets } from 'react-native-safe-area-context';

import { useSession, useUser } from '../auth/SessionProvider';
import { border, colors, fonts, radius, shadow, spacing } from '../theme';
import { Spinner } from './Spinner';

type Props = {
  /** Distance from the top safe-area edge to the bottom of the avatar. */
  anchorBottom: number;
  onClose: () => void;
};

/** Card under the avatar: who is signed in, and Sign out. Render it only while open. */
export function AccountMenu({ anchorBottom, onClose }: Props) {
  const insets = useSafeAreaInsets();
  const user = useUser();
  const { signOut } = useSession();
  const [signingOut, setSigningOut] = useState(false);

  // Signing out swaps the whole app over to the Sign in screen, which unmounts this menu.
  async function handleSignOut() {
    setSigningOut(true);
    try {
      await signOut();
    } finally {
      setSigningOut(false);
    }
  }

  return (
    <Modal visible transparent animationType="fade" onRequestClose={onClose} statusBarTranslucent>
      <Pressable
        style={styles.backdrop}
        onPress={onClose}
        disabled={signingOut}
        accessibilityRole="button"
        accessibilityLabel="Close account menu"
      />
      <View
        accessibilityViewIsModal
        style={[styles.card, { top: insets.top + anchorBottom + 10 }]}
      >
        <View style={styles.who}>
          {user.name.trim() !== '' && (
            <Text style={styles.name} numberOfLines={1}>
              {user.name}
            </Text>
          )}
          <Text style={styles.email} numberOfLines={1}>
            {user.email}
          </Text>
        </View>
        <Pressable
          onPress={handleSignOut}
          disabled={signingOut}
          accessibilityRole="button"
          accessibilityState={{ busy: signingOut, disabled: signingOut }}
          style={({ pressed }) => [styles.signOut, pressed && styles.pressed]}
        >
          {signingOut && <Spinner />}
          <Text style={styles.signOutText}>{signingOut ? 'Signing out…' : 'Sign out'}</Text>
        </Pressable>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  backdrop: { ...StyleSheet.absoluteFill, backgroundColor: 'rgba(17,17,17,0.15)' },
  card: {
    position: 'absolute',
    right: spacing.screenX,
    width: 260,
    padding: 16,
    gap: 14,
    backgroundColor: colors.card,
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: 20,
    boxShadow: shadow.md,
  },
  who: { gap: 2 },
  name: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink },
  email: { fontFamily: fonts.body, fontSize: 14, color: colors.inkSoft },
  signOut: {
    height: 48,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: radius.button,
    backgroundColor: colors.white,
    boxShadow: shadow.sm,
  },
  pressed: { boxShadow: shadow.pressed, transform: [{ translateX: 2 }, { translateY: 2 }] },
  signOutText: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink },
});
