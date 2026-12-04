import { useEffect, useRef, useState } from 'react';
import { Keyboard, ScrollView, StyleSheet, Text, View, type ScrollViewInstance } from 'react-native';

import { useUser } from '../auth/SessionProvider';
import { firstName } from '../auth/userName';
import { TabScreen } from '../components/TabScreen';
import { colors, em, fonts } from '../theme';
import { useVoiceCheckIn } from '../voice/useVoiceCheckIn';
import { MicButton } from './home/MicButton';
import { MicStatus } from './home/MicStatus';
import { SubmitButton } from './home/SubmitButton';
import { TranscriptBox } from './home/TranscriptBox';

/** Voice check-in: hold the mic, check the words, submit. */
export default function HomeScreen() {
  const name = firstName(useUser());
  const checkIn = useVoiceCheckIn();
  const scrollRef = useRef<ScrollViewInstance>(null);
  const keyboardOpen = useKeyboardOpen(() => scrollRef.current?.scrollToEnd());

  return (
    <TabScreen>
      <ScrollView
        ref={scrollRef}
        // Scrolling only while typing, so a drag can't steal the finger from the mic.
        scrollEnabled={keyboardOpen}
        keyboardShouldPersistTaps="handled"
        automaticallyAdjustKeyboardInsets
        showsVerticalScrollIndicator={false}
        contentContainerStyle={styles.content}
      >
        <View style={styles.greeting}>
          <Text style={styles.hello} accessibilityRole="header">
            Hello {name ?? 'there'}!
          </Text>
          <Text style={styles.prompt}>Hold the mic and tell me what you ate.</Text>
        </View>

        <View style={styles.micArea}>
          <MicButton
            phase={checkIn.phase}
            onPressIn={checkIn.pressIn}
            onPressOut={checkIn.release}
          />
          <MicStatus
            phase={checkIn.phase}
            notice={checkIn.notice}
            recordingStartedAt={checkIn.recordingStartedAt}
          />
        </View>

        <TranscriptBox
          value={checkIn.transcript}
          editable={checkIn.phase === 'ready'}
          transcribing={checkIn.phase === 'transcribing'}
          onChangeText={checkIn.edit}
          onFocus={() => scrollRef.current?.scrollToEnd()}
        />
        <SubmitButton
          phase={checkIn.phase}
          enabled={checkIn.canSubmit}
          failed={checkIn.sendFailed}
          onPress={checkIn.submit}
        />
      </ScrollView>
    </TabScreen>
  );
}

/** Whether the keyboard is up; calls `onShow` once it has opened. */
function useKeyboardOpen(onShow: () => void) {
  const [open, setOpen] = useState(false);
  const onShowRef = useRef(onShow);

  useEffect(() => {
    onShowRef.current = onShow;
  });

  useEffect(() => {
    const show = Keyboard.addListener('keyboardDidShow', () => {
      setOpen(true);
      onShowRef.current();
    });
    const hide = Keyboard.addListener('keyboardDidHide', () => setOpen(false));
    return () => {
      show.remove();
      hide.remove();
    };
  }, []);

  return open;
}

const styles = StyleSheet.create({
  content: { flexGrow: 1 },
  greeting: { marginTop: 22, gap: 6 },
  hello: {
    fontFamily: fonts.display,
    fontSize: 38,
    lineHeight: 40,
    letterSpacing: em(-0.03, 38),
    color: colors.ink,
  },
  prompt: { fontFamily: fonts.body, fontSize: 16, color: colors.inkSoft },
  micArea: { flex: 1, minHeight: 280, alignItems: 'center', justifyContent: 'center', gap: 14 },
});
