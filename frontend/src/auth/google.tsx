import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';
import {
  GoogleSignin,
  isErrorWithCode,
  isSuccessResponse,
  statusCodes,
} from '@react-native-google-signin/google-signin';

import { GoogleMark } from '../components/GoogleMark';
import { Spinner } from '../components/Spinner';
import { GOOGLE_IOS_CLIENT_ID, GOOGLE_WEB_CLIENT_ID } from '../config';
import { border, colors, fonts, radius, shadow } from '../theme';
import type { GoogleSignInButtonProps } from './googleTypes';

// Native (iOS/Android) sign-in. The web build uses google.web.tsx instead.
GoogleSignin.configure({
  webClientId: GOOGLE_WEB_CLIENT_ID,
  iosClientId: GOOGLE_IOS_CLIENT_ID,
});

export function GoogleSignInButton({ busy, onIdToken, onError }: GoogleSignInButtonProps) {
  const [signingIn, setSigningIn] = useState(false);
  const loading = busy || signingIn;

  const handlePress = async () => {
    setSigningIn(true);
    try {
      await GoogleSignin.hasPlayServices();
      const response = await GoogleSignin.signIn();
      if (!isSuccessResponse(response)) return; // cancelled: stay, no error

      const { idToken } = response.data;
      if (!idToken) throw new Error('Google did not return an ID token');
      onIdToken(idToken);
    } catch (e) {
      if (isErrorWithCode(e) && e.code === statusCodes.IN_PROGRESS) return;
      onError(e instanceof Error ? e.message : 'Google sign-in failed');
    } finally {
      setSigningIn(false);
    }
  };

  return (
    <Pressable
      onPress={handlePress}
      disabled={loading}
      accessibilityRole="button"
      accessibilityLabel="Continue with Google"
      accessibilityState={{ disabled: loading, busy: loading }}
      style={({ pressed }) => [styles.button, pressed && styles.pressed]}
    >
      <View style={styles.mark}>{loading ? <Spinner size={18} /> : <GoogleMark />}</View>
      <Text style={styles.label}>Continue with Google</Text>
    </Pressable>
  );
}

export async function signOutOfGoogle(): Promise<void> {
  await GoogleSignin.signOut();
}

const styles = StyleSheet.create({
  button: {
    height: 58,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 12,
    backgroundColor: colors.white,
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: radius.button,
    boxShadow: shadow.sm,
  },
  pressed: { boxShadow: shadow.pressed, transform: [{ translateX: 2 }, { translateY: 2 }] },
  mark: { width: 24, height: 24, alignItems: 'center', justifyContent: 'center' },
  label: { fontFamily: fonts.bodyBold, fontSize: 17, color: colors.ink },
});
