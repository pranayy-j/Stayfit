import { useEffect, useState } from 'react';
import { Animated, Easing } from 'react-native';

/** A value that eases between `from` and `to` and back, forever (1.2 s per cycle by default). */
export function usePulse(from: number, to: number, cycleMs = 1200) {
  const [value] = useState(() => new Animated.Value(from));

  useEffect(() => {
    const half = { duration: cycleMs / 2, easing: Easing.inOut(Easing.ease), useNativeDriver: true };
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(value, { toValue: to, ...half }),
        Animated.timing(value, { toValue: from, ...half }),
      ]),
    );
    loop.start();
    return () => loop.stop();
  }, [value, from, to, cycleMs]);

  return value;
}
