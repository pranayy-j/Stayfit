import { useEffect, useState } from 'react';
import { Animated, Linking, Pressable, StyleSheet, Text, View } from 'react-native';

import { usePulse } from '../../components/usePulse';
import { colors, fonts, radius } from '../../theme';
import { formatElapsed } from '../../utils/time';
import type { Notice, Phase } from '../../voice/useVoiceCheckIn';

const LABEL: Record<Phase, string> = {
  idle: 'Hold to talk, tell me what you had',
  recording: '',
  transcribing: 'Got it! Transcribing…',
  ready: 'Hold and add more',
  sending: 'Hold to talk, tell me what you had',
  sent: 'Hold to talk, tell me what you had',
};

const NOTICE_TEXT: Record<Notice, string> = {
  'too-short': 'Hold the mic a little longer',
  permission: 'Stayfit needs the microphone to hear you',
  'heard-nothing': "Didn't catch that. Hold the mic and try again.",
  'mic-error': "Couldn't hear you. Try again.",
};

type Props = { phase: Phase; notice: Notice | null; recordingStartedAt: number | null };

/** The line under the mic: a hint, the live recording pill, or a short notice. */
export function MicStatus({ phase, notice, recordingStartedAt }: Props) {
  if (phase === 'recording' && recordingStartedAt !== null) {
    return <RecordingPill startedAt={recordingStartedAt} />;
  }
  if (notice) {
    return (
      <View style={styles.notice} accessibilityLiveRegion="polite">
        <Text style={styles.noticeText}>{NOTICE_TEXT[notice]}</Text>
        {notice === 'permission' && (
          <Pressable
            onPress={() => Linking.openSettings()}
            accessibilityRole="button"
            hitSlop={12}
          >
            <Text style={styles.settingsLink}>Open settings</Text>
          </Pressable>
        )}
      </View>
    );
  }
  return <Text style={styles.label}>{LABEL[phase]}</Text>;
}

function RecordingPill({ startedAt }: { startedAt: number }) {
  const [now, setNow] = useState(() => Date.now());
  const dotOpacity = usePulse(1, 0.35, 1000);

  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(id);
  }, []);

  return (
    <View style={styles.pill}>
      <Animated.View accessible={false} style={[styles.dot, { opacity: dotOpacity }]} />
      <Text style={styles.pillText}>
        Recording {formatElapsed(now - startedAt)} · release to stop
      </Text>
    </View>
  );
}

const styles = StyleSheet.create({
  label: { fontFamily: fonts.bodyBold, fontSize: 15, color: colors.ink, paddingVertical: 8 },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 8,
    backgroundColor: colors.ink,
    paddingVertical: 8,
    paddingHorizontal: 14,
    borderRadius: radius.pill,
  },
  dot: { width: 10, height: 10, borderRadius: 5, backgroundColor: colors.yolk },
  pillText: { fontFamily: fonts.bodyBold, fontSize: 14, color: colors.white },
  notice: { alignItems: 'center', gap: 4, paddingVertical: 4 },
  noticeText: {
    fontFamily: fonts.bodySemi,
    fontSize: 14,
    color: colors.inkSoft,
    textAlign: 'center',
  },
  settingsLink: {
    fontFamily: fonts.bodyBold,
    fontSize: 14,
    color: colors.ink,
    textDecorationLine: 'underline',
    paddingVertical: 8,
  },
});
