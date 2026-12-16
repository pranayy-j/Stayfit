import { Pressable, StyleSheet, Text, View } from 'react-native';

import { CheckIcon } from '../../components/icons';
import { Spinner } from '../../components/Spinner';
import { border, colors, fonts, radius, shadow } from '../../theme';
import type { Phase, SendError } from '../../voice/useVoiceCheckIn';

const ERROR_TEXT: Record<SendError, string> = {
  failed: "Couldn't send. Try again.",
  'not-eating': "This doesn't mention any food or drink. What did you have?",
  limit: "You've used today's updates. More after midnight.",
};

type Props = { phase: Phase; enabled: boolean; error: SendError | null; onPress: () => void };

/** Full-width Submit; its look follows the check-in phase (DESIGN.md §4.2). */
export function SubmitButton({ phase, enabled, error, onPress }: Props) {
  return (
    <View style={styles.wrap}>
      {phase === 'sent' ? (
        <View style={[styles.button, styles.sent]} role="status">
          <CheckIcon />
          <Text style={styles.statusText}>Sent to your coach</Text>
        </View>
      ) : phase === 'transcribing' || phase === 'sending' ? (
        <View
          style={[styles.button, phase === 'sending' ? styles.sending : styles.transcribing]}
          accessibilityState={{ busy: true }}
        >
          <Spinner size={16} />
          <Text style={styles.statusText}>
            {phase === 'sending' ? 'Sending…' : 'Generating transcript…'}
          </Text>
        </View>
      ) : (
        <Pressable
          onPress={onPress}
          disabled={!enabled}
          accessibilityRole="button"
          accessibilityState={{ disabled: !enabled }}
          style={({ pressed }) => [
            styles.button,
            enabled ? styles.enabled : styles.disabled,
            enabled && pressed && styles.pressed,
          ]}
        >
          <Text style={[styles.submitText, !enabled && styles.disabledText]}>Submit</Text>
        </Pressable>
      )}
      {error && (
        <Text style={styles.error} accessibilityLiveRegion="polite">
          {ERROR_TEXT[error]}
        </Text>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { marginTop: 16, gap: 8 },
  button: {
    height: 56,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 10,
    borderWidth: border.base,
    borderColor: colors.ink,
    borderRadius: radius.button,
  },
  enabled: { backgroundColor: colors.yolk, boxShadow: shadow.sm },
  pressed: { boxShadow: shadow.pressed, transform: [{ translateX: 2 }, { translateY: 2 }] },
  disabled: { backgroundColor: colors.disabled },
  transcribing: { backgroundColor: colors.yolkPale },
  sending: { backgroundColor: colors.yolk },
  sent: { backgroundColor: colors.green, gap: 8 },
  submitText: { fontFamily: fonts.bodyBold, fontSize: 17, color: colors.ink },
  disabledText: { color: colors.disabledText },
  statusText: { fontFamily: fonts.bodyBold, fontSize: 16, color: colors.ink },
  error: { fontFamily: fonts.bodySemi, fontSize: 14, color: colors.ink, textAlign: 'center' },
});
