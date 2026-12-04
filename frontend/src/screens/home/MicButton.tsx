import { Animated, Pressable, StyleSheet, View } from 'react-native';

import { MicIcon } from '../../components/icons';
import { usePulse } from '../../components/usePulse';
import { border, colors, shadow } from '../../theme';
import type { Phase } from '../../voice/useVoiceCheckIn';

type Props = {
  phase: Phase;
  onPressIn: () => void;
  onPressOut: () => void;
};

/** The big hold-to-talk mic. Pushed in with pulsing rings while recording; pale while busy. */
export function MicButton({ phase, onPressIn, onPressOut }: Props) {
  const recording = phase === 'recording';
  const busy = phase === 'transcribing' || phase === 'sending';

  return (
    <Pressable
      onPressIn={onPressIn}
      onPressOut={onPressOut}
      disabled={busy}
      accessibilityRole="button"
      accessibilityLabel="Hold to record"
      accessibilityState={{ busy, disabled: busy }}
      style={styles.area}
    >
      {recording && <RecordingRings />}
      <View
        style={[
          styles.disk,
          recording && styles.diskPressed,
          busy && styles.diskBusy,
        ]}
      >
        <MicIcon
          size={68}
          strokeWidth={2}
          capsuleFill={busy ? colors.yolkPale : colors.yolk}
          withBase
        />
      </View>
    </Pressable>
  );
}

function RecordingRings() {
  const scale = usePulse(0.94, 1.03);
  return (
    <>
      <Animated.View
        accessible={false}
        style={[styles.ring, styles.outerRing, { transform: [{ scale }] }]}
      />
      <View accessible={false} style={[styles.ring, styles.innerRing]} />
    </>
  );
}

const styles = StyleSheet.create({
  area: { width: 224, height: 224, alignItems: 'center', justifyContent: 'center' },
  disk: {
    width: 168,
    height: 168,
    borderRadius: 84,
    borderWidth: border.thick,
    borderColor: colors.ink,
    backgroundColor: colors.green,
    boxShadow: shadow.md,
    alignItems: 'center',
    justifyContent: 'center',
  },
  diskPressed: {
    boxShadow: shadow.pressed,
    transform: [{ translateX: 4 }, { translateY: 4 }],
  },
  diskBusy: { backgroundColor: colors.greenMuted, boxShadow: '3px 3px 0px #111111' },
  ring: { position: 'absolute', borderRadius: 999, borderColor: colors.ink, borderWidth: border.base },
  outerRing: { width: 224, height: 224, backgroundColor: colors.yolkLight },
  innerRing: { width: 188, height: 188, backgroundColor: colors.yolk, borderStyle: 'dashed' },
});
