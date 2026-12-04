import { useState } from 'react';
import { Linking, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { GoogleSignInButton } from '../auth/google';
import { useSession } from '../auth/SessionProvider';
import { LogoTile } from '../components/Logo';
import { PRIVACY_URL, TERMS_URL } from '../config';
import { border, colors, em, fonts, radius, shadow, spacing } from '../theme';

const SIGN_IN_FAILED = "Couldn't sign you in. Try again.";

export default function SignInScreen() {
  const { signIn } = useSession();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleIdToken = async (idToken: string) => {
    setBusy(true);
    setError(null);
    try {
      // On success the root guard replaces this screen with the tabs.
      await signIn(idToken);
    } catch {
      setError(SIGN_IN_FAILED);
      setBusy(false);
    }
  };

  return (
    <SafeAreaView style={styles.screen}>
      <Decorations />

      <View style={styles.hero}>
        <LogoTile size="large" />
        <Text style={styles.wordmark} accessibilityRole="header">
          Stayfit
        </Text>
        <Text style={styles.tagline}>Speak it. Track it. Stay fit.</Text>
      </View>

      <View style={styles.card}>
        <View style={styles.cardText}>
          <Text style={styles.welcome}>Welcome</Text>
          <Text style={styles.subtitle}>Sign in to start your first voice check-in.</Text>
        </View>
        <GoogleSignInButton
          busy={busy}
          onIdToken={handleIdToken}
          onError={() => setError(SIGN_IN_FAILED)}
        />
        {error && (
          <Text style={styles.error} accessibilityLiveRegion="polite">
            {error}
          </Text>
        )}
        <Text style={styles.finePrint}>
          By continuing you agree to our <LegalLink label="Terms" url={TERMS_URL} /> and{' '}
          <LegalLink label="Privacy Policy" url={PRIVACY_URL} />.
        </Text>
      </View>
    </SafeAreaView>
  );
}

function LegalLink({ label, url }: { label: string; url: string | undefined }) {
  return (
    <Text
      style={styles.link}
      accessibilityRole="link"
      onPress={url ? () => Linking.openURL(url) : undefined}
    >
      {label}
    </Text>
  );
}

/** The three outlined circles behind the logo. Decoration only. */
function Decorations() {
  return (
    <View style={StyleSheet.absoluteFill} pointerEvents="none" accessible={false}>
      <View style={[styles.circle, styles.bigYolk]} />
      <View style={[styles.circle, styles.hollow]} />
      <View style={[styles.circle, styles.dot]} />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: {
    flex: 1,
    overflow: 'hidden',
    backgroundColor: colors.green,
    paddingTop: 32,
    paddingHorizontal: spacing.screenX,
    paddingBottom: 36,
  },
  circle: { position: 'absolute', borderRadius: 999, borderColor: colors.ink },
  bigYolk: {
    top: -90,
    right: -110,
    width: 280,
    height: 280,
    borderWidth: border.thick,
    backgroundColor: colors.yolk,
  },
  hollow: { top: 250, left: -70, width: 150, height: 150, borderWidth: border.thick },
  dot: {
    top: 120,
    left: 46,
    width: 22,
    height: 22,
    borderWidth: border.base,
    backgroundColor: colors.yolk,
  },
  hero: { flex: 1, alignItems: 'center', justifyContent: 'center', gap: 18 },
  wordmark: {
    marginTop: 10,
    fontFamily: fonts.display,
    fontSize: 64,
    lineHeight: 68,
    letterSpacing: em(-0.03, 64),
    color: colors.ink,
  },
  tagline: { fontFamily: fonts.bodySemi, fontSize: 18, color: colors.ink },
  card: {
    backgroundColor: colors.card,
    borderWidth: border.thick,
    borderColor: colors.ink,
    borderRadius: radius.card,
    boxShadow: shadow.md,
    paddingTop: 22,
    paddingHorizontal: 20,
    paddingBottom: 20,
    gap: 14,
  },
  cardText: { gap: 4 },
  welcome: {
    fontFamily: fonts.display,
    fontSize: 26,
    letterSpacing: em(-0.02, 26),
    color: colors.ink,
  },
  subtitle: { fontFamily: fonts.body, fontSize: 15, color: colors.inkSoft },
  error: { fontFamily: fonts.bodySemi, fontSize: 14, color: colors.ink, textAlign: 'center' },
  finePrint: {
    fontFamily: fonts.body,
    fontSize: 12.5,
    lineHeight: 18,
    color: colors.inkMuted,
    textAlign: 'center',
  },
  link: { color: colors.ink, textDecorationLine: 'underline' },
});
