import { useEffect, useState } from 'react';
import { Animated, Easing } from 'react-native';

import { colors } from '../theme';

/** Black ring with a transparent top, turning once every 0.9 s. */
export function Spinner({ size = 16 }: { size?: number }) {
  const [turn] = useState(() => new Animated.Value(0));

  useEffect(() => {
    const loop = Animated.loop(
      Animated.timing(turn, {
        toValue: 1,
        duration: 900,
        easing: Easing.linear,
        useNativeDriver: true,
      }),
    );
    loop.start();
    return () => loop.stop();
  }, [turn]);

  const rotate = turn.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '360deg'] });

  return (
    <Animated.View
      accessible={false}
      style={{
        width: size,
        height: size,
        borderRadius: size / 2,
        borderWidth: 2.5,
        borderColor: colors.ink,
        borderTopColor: 'transparent',
        transform: [{ rotate }],
      }}
    />
  );
}
