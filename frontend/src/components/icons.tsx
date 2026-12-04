import type React from 'react';
import Svg, { Circle, Path, Rect } from 'react-native-svg';

import { colors } from '../theme';

type IconProps = { size?: number; strokeWidth?: number };

type MicProps = IconProps & {
  /** Capsule fill; omit for an outline-only mic (tab bar). */
  capsuleFill?: string;
  /** Draw the base line under the stand (big mic button). */
  withBase?: boolean;
};

export function MicIcon({ size = 20, strokeWidth = 2.2, capsuleFill, withBase = false }: MicProps) {
  return (
    <Svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={colors.ink}
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <Rect x={9} y={2.5} width={6} height={12} rx={3} fill={capsuleFill ?? 'none'} />
      <Path d="M5 11a7 7 0 0 0 14 0" />
      <Path d="M12 18v3.5" />
      {withBase && <Path d="M8.5 21.5h7" />}
    </Svg>
  );
}

export function BarChartIcon({ size = 20, strokeWidth = 2.2 }: IconProps) {
  return (
    <Svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={colors.ink}
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <Path d="M4 20h16" />
      <Rect x={5} y={11} width={3.5} height={6} rx={1} />
      <Rect x={10.25} y={6} width={3.5} height={11} rx={1} />
      <Rect x={15.5} y={9} width={3.5} height={8} rx={1} />
    </Svg>
  );
}

export function PencilIcon({ size = 14, strokeWidth = 2.2 }: IconProps) {
  return (
    <Svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={colors.ink}
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <Path d="M4 20h4L19 9l-4-4L4 16z" />
      <Path d="M13.5 6.5l4 4" />
    </Svg>
  );
}

export function CheckIcon({ size = 20, strokeWidth = 2.6 }: IconProps) {
  return (
    <Svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={colors.ink}
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <Path d="M5 12.5l4.5 4.5L19 7.5" />
    </Svg>
  );
}

function StrokeIcon({
  size,
  strokeWidth,
  children,
}: Required<IconProps> & { children: React.ReactNode }) {
  return (
    <Svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke={colors.ink}
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {children}
    </Svg>
  );
}

export function CalendarIcon({ size = 20, strokeWidth = 2.2 }: IconProps) {
  return (
    <StrokeIcon size={size} strokeWidth={strokeWidth}>
      <Rect x={3} y={5} width={18} height={16} rx={2.5} fill={colors.yolk} />
      <Path d="M3 10h18" />
      <Path d="M8 3v4" />
      <Path d="M16 3v4" />
    </StrokeIcon>
  );
}

export function ClockIcon({ size = 14, strokeWidth = 2.2 }: IconProps) {
  return (
    <StrokeIcon size={size} strokeWidth={strokeWidth}>
      <Circle cx={12} cy={12} r={9} />
      <Path d="M12 7v5l3 2" />
    </StrokeIcon>
  );
}

export function ChevronIcon({
  direction,
  size = 20,
  strokeWidth = 2.6,
}: IconProps & { direction: 'left' | 'right' }) {
  return (
    <StrokeIcon size={size} strokeWidth={strokeWidth}>
      <Path d={direction === 'left' ? 'M15 5l-7 7 7 7' : 'M9 5l7 7-7 7'} />
    </StrokeIcon>
  );
}
