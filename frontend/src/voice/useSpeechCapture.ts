import { useCallback, useMemo, useRef } from 'react';
import { getLocales } from 'expo-localization';
import {
  ExpoSpeechRecognitionModule,
  useSpeechRecognitionEvent,
} from 'expo-speech-recognition';

export type CaptureFailure = 'no-speech' | 'not-allowed' | 'error';

export type StartResult =
  | 'started'
  /** Permission was just granted in a system dialog; the finger is gone, so hold again. */
  | 'granted-now'
  | 'denied';

type Handlers = {
  /** Called once per capture with the full text, after `stop()`. */
  onTranscript: (text: string) => void;
  onFailure: (reason: CaptureFailure) => void;
};

/**
 * On-device speech-to-text for hold-to-talk. `start()` on finger down, `stop()` on release
 * (the final text arrives through `onTranscript`), `abort()` to discard.
 */
export function useSpeechCapture({ onTranscript, onFailure }: Handlers) {
  const finals = useRef<string[]>([]);
  const interim = useRef('');
  // Set when the capture is discarded or has already reported a failure: `end` then stays quiet.
  const settled = useRef(true);

  const fail = (reason: CaptureFailure) => {
    if (settled.current) return;
    settled.current = true;
    onFailure(reason);
  };

  useSpeechRecognitionEvent('result', (event) => {
    const text = event.results[0]?.transcript ?? '';
    // iOS sends growing partials then one final; Android sends a final per segment.
    if (event.isFinal) {
      finals.current.push(text);
      interim.current = '';
    } else {
      interim.current = text;
    }
  });

  useSpeechRecognitionEvent('error', (event) => {
    if (event.error === 'aborted' || event.error === 'no-speech') return; // handled at `end`
    fail(event.error === 'not-allowed' ? 'not-allowed' : 'error');
  });

  useSpeechRecognitionEvent('end', () => {
    if (settled.current) return;
    const text = [...finals.current, interim.current].join(' ').replace(/\s+/g, ' ').trim();
    if (!text) {
      fail('no-speech');
      return;
    }
    settled.current = true;
    onTranscript(text);
  });

  const start = useCallback(async (): Promise<StartResult> => {
    const current = await ExpoSpeechRecognitionModule.getPermissionsAsync();
    if (!current.granted) {
      if (!current.canAskAgain) return 'denied';
      const asked = await ExpoSpeechRecognitionModule.requestPermissionsAsync();
      return asked.granted ? 'granted-now' : 'denied';
    }
    finals.current = [];
    interim.current = '';
    settled.current = false;
    ExpoSpeechRecognitionModule.start({
      // The phone's language; English, Hindi and Hinglish speakers all use the app.
      lang: getLocales()[0]?.languageTag ?? 'en-US',
      interimResults: true,
      continuous: true,
      addsPunctuation: true,
      iosTaskHint: 'dictation',
    });
    return 'started';
  }, []);

  const stop = useCallback(() => ExpoSpeechRecognitionModule.stop(), []);

  const abort = useCallback(() => {
    settled.current = true;
    ExpoSpeechRecognitionModule.abort();
  }, []);

  return useMemo(() => ({ start, stop, abort }), [start, stop, abort]);
}
