import { useCallback, useEffect, useRef, useState } from 'react';
import { AccessibilityInfo, AppState, Keyboard } from 'react-native';
import * as Haptics from 'expo-haptics';
import { useFocusEffect } from 'expo-router';

import {
  MAX_TRANSCRIPT_CHARS,
  isDailyLimitReached,
  isNotEatingUpdate,
  postVoiceUpdate,
} from '../api/client';
import { toLocalIsoString } from '../utils/time';
import { type CaptureFailure, useSpeechCapture } from './useSpeechCapture';

export type Phase = 'idle' | 'recording' | 'transcribing' | 'ready' | 'sending' | 'sent';

/** Why Submit didn't go through: the send failed, it isn't an eating update, or today is full. */
export type SendError = 'failed' | 'not-eating' | 'limit';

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

/** Phases in which the box can be typed in and submitted. */
const isEditable = (phase: Phase) => phase === 'idle' || phase === 'ready';

/** Puts what was just said after what is already in the box. */
const appendSpoken = (typed: string, spoken: string) =>
  [typed.trim(), spoken].filter(Boolean).join(' ').slice(0, MAX_TRANSCRIPT_CHARS);

const tap = () => Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Light).catch(() => {});

/**
 * The Home check-in flow (BEHAVIOR.md §4): type and/or hold to record, release to transcribe
 * on the device, edit, submit. What is said is added after any text already in the box. The
 * screen renders `phase` and calls the handlers.
 */
export function useVoiceCheckIn({ onSubmitted }: { onSubmitted?: () => void } = {}) {
  const [phase, setPhase] = useState<Phase>('idle');
  const [transcript, setTranscript] = useState('');
  const [recordingStartedAt, setRecordingStartedAt] = useState<number | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [sendError, setSendError] = useState<SendError | null>(null);

  // Handlers run from native events and timers, so they read the live values from refs.
  const phaseRef = useRef<Phase>('idle');
  const startedAtRef = useRef(0);
  // When the speech now in the box was recorded (the first recording since it was last cleared).
  const recordedAtRef = useRef<Date | null>(null);
  const recordingFromRef = useRef<Date | null>(null);
  const pressingRef = useRef(false);
  const startingRef = useRef(false);
  const maxTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const noticeTimer = useRef<ReturnType<typeof setTimeout>>(undefined);
  const sentTimer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const go = useCallback((next: Phase) => {
    phaseRef.current = next;
    setPhase(next);
  }, []);

  // The box's text, for handlers that run from native events and timers.
  const transcriptRef = useRef('');
  useEffect(() => {
    transcriptRef.current = transcript;
  }, [transcript]);

  /** Back to waiting: "ready" (Hold to add more) if the box has text, else "idle" (Hold to talk). */
  const settle = useCallback(
    (text = transcriptRef.current) => go(text.trim() ? 'ready' : 'idle'),
    [go],
  );

  const showNotice = useCallback((next: Notice | null, autoHideMs?: number) => {
    clearTimeout(noticeTimer.current);
    setNotice(next);
    if (next && autoHideMs) noticeTimer.current = setTimeout(() => setNotice(null), autoHideMs);
  }, []);

  const speech = useSpeechCapture({
    onTranscript: (text) => {
      recordedAtRef.current ??= recordingFromRef.current;
      setTranscript((typed) => appendSpoken(typed, text));
      go('ready');
    },
    onFailure: (reason) => {
      // Whatever was typed before recording stays in the box.
      settle();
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
      settle();
      showNotice('too-short', TOO_SHORT_NOTICE_MS);
      return;
    }
    speech.stop();
    go('transcribing');
    AccessibilityInfo.announceForAccessibility('Transcribing');
  }, [go, settle, showNotice, speech]);

  /** Finger down on the mic. */
  const pressIn = useCallback(async () => {
    const current = phaseRef.current;
    if (!isEditable(current) || startingRef.current) return;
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
      Keyboard.dismiss();
      recordingFromRef.current = new Date();
      startedAtRef.current = Date.now();
      setRecordingStartedAt(startedAtRef.current);
      go('recording');
      AccessibilityInfo.announceForAccessibility('Recording');
      maxTimer.current = setTimeout(release, MAX_RECORDING_MS);
    } catch {
      settle();
      showNotice('mic-error');
    } finally {
      startingRef.current = false;
    }
  }, [go, release, settle, showNotice, speech]);

  /** Throws the recording away (user left the Home tab). */
  const discard = useCallback(() => {
    pressingRef.current = false;
    if (phaseRef.current !== 'recording') return;
    clearTimeout(maxTimer.current);
    setRecordingStartedAt(null);
    speech.abort();
    settle();
  }, [settle, speech]);

  const edit = useCallback(
    (text: string) => {
      if (!text.trim()) recordedAtRef.current = null; // box cleared: start afresh
      setTranscript(text);
      setSendError(null);
      settle(text);
    },
    [settle],
  );

  const submit = useCallback(async () => {
    const text = transcript.trim();
    if (!isEditable(phaseRef.current) || !text) return;
    Keyboard.dismiss();
    go('sending');
    setSendError(null);
    try {
      // Typed only, nothing recorded: the time of sending is when the user told us.
      await postVoiceUpdate(text, toLocalIsoString(recordedAtRef.current ?? new Date()));
    } catch (e) {
      // Nothing was stored. Keep the words so the user can edit them or record again.
      go('ready');
      if (isDailyLimitReached(e)) {
        setSendError('limit');
        onSubmitted?.(); // the count on screen may be behind
      } else {
        setSendError(isNotEatingUpdate(e) ? 'not-eating' : 'failed');
      }
      return;
    }
    onSubmitted?.();
    go('sent');
    sentTimer.current = setTimeout(() => {
      recordedAtRef.current = null;
      setTranscript('');
      go('idle');
    }, SENT_MS);
  }, [go, onSubmitted, transcript]);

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
    editable: isEditable(phase),
    canSubmit: isEditable(phase) && transcript.trim().length > 0,
    pressIn,
    release,
    edit,
    submit,
  };
}
