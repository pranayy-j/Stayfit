import { useCallback, useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, AppState, Keyboard } from 'react-native';
import * as Haptics from 'expo-haptics';
import { useFocusEffect } from 'expo-router';

import { isNotEatingUpdate, postVoiceUpdate } from '../api/client';
import { toLocalIsoString } from '../utils/time';
import { type CaptureFailure, useSpeechCapture } from './useSpeechCapture';

export type Phase = 'idle' | 'recording' | 'transcribing' | 'ready' | 'sending' | 'sent';

/** Why Submit didn't go through: the send failed, or the API said it isn't an eating update. */
export type SendError = 'failed' | 'not-eating';

/** Short message under the mic. */
export type Notice = 'too-short' | 'permission' | 'heard-nothing' | 'mic-error';

const MIN_RECORDING_MS = 1_000;
const MAX_RECORDING_MS = 120_000;
const TOO_SHORT_NOTICE_MS = 2_000;
const SENT_MS = 2_000;

const FAILURE_NOTICE: Record<CaptureFailure, Notice> = {
  'not-allowed': 'permission',
  'no-speech': 'heard-nothing',
  error: 'mic-error',
};

const tap = () => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});

/**
 * The Home check-in flow (BEHAVIOR.md §4): hold to record, release to transcribe on the
 * device, edit, submit. The screen renders `phase` and calls the handlers.
 */
export function useVoiceCheckIn() {
  const [phase, setPhase] = useState<Phase>('idle');
  const [transcript, setTranscript] = useState('');
  const [recordingStartedAt, setRecordingStartedAt] = useState<number | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [sendError, setSendError] = useState<SendError | null>(null);

  // Handlers run from native events and timers, so they read the live values from refs.
  const phaseRef = useRef<Phase>('idle');
  const startedAtRef = useRef(0);
  const recordedAtRef = useRef<Date | null>(null);
  const pressingRef = useRef(false);
  const startingRef = useRef(false);
  const maxTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const noticeTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const sentTimer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const go = useCallback((next: Phase) => {
    phaseRef.current = next;
    setPhase(next);
  }, []);

  const showNotice = useCallback((next: Notice | null, autoHideMs?: number) => {
    clearTimeout(noticeTimer.current);
    setNotice(next);
    if (next && autoHideMs) noticeTimer.current = setTimeout(() => setNotice(null), autoHideMs);
  }, []);

  const speech = useSpeechCapture({
    onTranscript: (text) => {
      setTranscript(text);
      go('ready');
    },
    onFailure: (reason) => {
      setTranscript('');
      go('idle');
      showNotice(FAILURE_NOTICE[reason]);
    },
  });

  /** Finger lifted (or slid off, app backgrounded, 2:00 reached). */
  const release = useCallback(() => {
    pressingRef.current = false;
    if (phaseRef.current !== 'recording') return;
    clearTimeout(maxTimer.current);
    setRecordingStartedAt(null);
    tap();
    if (Date.now() - startedAtRef.current < MIN_RECORDING_MS) {
      speech.abort();
      go('idle');
      showNotice('too-short', TOO_SHORT_NOTICE_MS);
      return;
    }
    speech.stop();
    go('transcribing');
    AccessibilityInfo.announceForAccessibility('Transcribing');
  }, [go, showNotice, speech]);

  /** Finger down on the mic. */
  const pressIn = useCallback(async () => {
    const current = phaseRef.current;
    if ((current !== 'idle' && current !== 'ready') || startingRef.current) return;
    pressingRef.current = true;
    startingRef.current = true;
    showNotice(null);
    setSendError(null);
    try {
      const result = await speech.start();
      if (result === 'denied') return showNotice('permission');
      if (result === 'granted-now') return; // the dialog took the finger; hold again
      if (!pressingRef.current) {
        // Released while recognition was starting.
        speech.abort();
        return showNotice('too-short', TOO_SHORT_NOTICE_MS);
      }
      tap();
      recordedAtRef.current = new Date();
      startedAtRef.current = Date.now();
      setRecordingStartedAt(startedAtRef.current);
      setTranscript('');
      go('recording');
      AccessibilityInfo.announceForAccessibility('Recording');
      maxTimer.current = setTimeout(release, MAX_RECORDING_MS);
    } catch {
      go('idle');
      showNotice('mic-error');
    } finally {
      startingRef.current = false;
    }
  }, [go, release, showNotice, speech]);

  /** Throws the recording away (user left the Home tab). */
  const discard = useCallback(() => {
    pressingRef.current = false;
    if (phaseRef.current !== 'recording') return;
    clearTimeout(maxTimer.current);
    setRecordingStartedAt(null);
    speech.abort();
    go('idle');
  }, [go, speech]);

  const edit = useCallback((text: string) => {
    setTranscript(text);
    setSendError(null);
  }, []);

  const submit = useCallback(async () => {
    const text = transcript.trim();
    if (phaseRef.current !== 'ready' || !text) return;
    Keyboard.dismiss();
    go('sending');
    setSendError(null);
    try {
      await postVoiceUpdate(text, toLocalIsoString(recordedAtRef.current ?? new Date()));
    } catch (e) {
      // Nothing was stored. Keep the words so the user can edit them or record again.
      go('ready');
      setSendError(isNotEatingUpdate(e) ? 'not-eating' : 'failed');
      return;
    }
    go('sent');
    sentTimer.current = setTimeout(() => {
      setTranscript('');
      go('idle');
    }, SENT_MS);
  }, [go, transcript]);

  // Backgrounding the app (or a call) counts as lifting the finger.
  useEffect(() => {
    const sub = AppState.addEventListener('change', (state) => {
      if (state !== 'active') release();
    });
    return () => sub.remove();
  }, [release]);

  // Leaving the Home tab mid-recording discards it; requests in flight carry on.
  useFocusEffect(useCallback(() => discard, [discard]));

  useEffect(
    () => () => {
      clearTimeout(maxTimer.current);
      clearTimeout(noticeTimer.current);
      clearTimeout(sentTimer.current);
    },
    [],
  );

  return {
    phase,
    transcript,
    recordingStartedAt,
    notice,
    sendError,
    canSubmit: phase === 'ready' && transcript.trim().length > 0,
    pressIn,
    release,
    edit,
    submit,
  };
}
