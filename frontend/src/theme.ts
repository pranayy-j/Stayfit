// Design tokens. Source of truth: design/stayfit-screens-handoff/DESIGN.md.

export const colors = {
  green: '#5ADB1F', // primary: sign-in background, mic, active tab
  greenPale: '#F1FCE6', // app background on main screens
  greenMuted: '#C9EFB0', // disabled / busy mic fill
  yolk: '#FFC21A', // secondary: logo tile, avatar, Submit
  yolkLight: '#FFE27A', // outer recording ring
  yolkPale: '#FFE7A0', // loading button fill, busy mic capsule
  ink: '#111111', // outlines, text, hard shadows
  inkSoft: '#333333', // secondary text
  inkMuted: '#3A3A3A', // inactive tab label
  placeholder: '#6B6B6B',
  disabled: '#E4E6DC',
  disabledText: '#4A4A4A',
  future: '#9A9A92', // future days in the calendar
  white: '#FFFFFF',
  card: '#FFFDF4',
  backdrop: 'rgba(17,17,17,0.45)',
} as const;

export const border = { thin: 2, base: 2.5, thick: 3, logo: 3.5 } as const;

export const radius = {
  input: 16,
  button: 16,
  card: 26,
  logoSmall: 12,
  logoLarge: 34,
  pill: 999,
} as const;

// Hard, un-blurred offset shadows, for the `boxShadow` style prop.
export const shadow = {
  xs: '3px 3px 0px #111111', // calendar button, Today button
  sm: '4px 4px 0px #111111', // buttons
  md: '6px 6px 0px #111111', // mic, cards
  lg: '7px 7px 0px #111111', // big logo tile
  pressed: '2px 2px 0px #111111',
} as const;

export const fonts = {
  display: 'BricolageGrotesque_800ExtraBold', // headings, wordmark
  body: 'Figtree_400Regular',
  bodyMedium: 'Figtree_500Medium',
  bodySemi: 'Figtree_600SemiBold',
  bodyBold: 'Figtree_700Bold',
  bodyExtraBold: 'Figtree_800ExtraBold',
} as const;

export const spacing = { screenX: 24 } as const;

/** CSS `letter-spacing: Nem` → React Native points. */
export const em = (value: number, fontSize: number) => value * fontSize;
