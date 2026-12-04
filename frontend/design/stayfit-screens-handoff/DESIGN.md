# Stayfit — Design spec

Source of truth for the app's look. Every screen state is a standalone HTML file in `design/screens/` (open in a browser; exact sizes, colours and copy are in the inline styles) — visual references, not app code. What each button does is in `BEHAVIOR.md`.

Target: React Native (Expo). Reference frame: 390 × 844 (iPhone 14/15). Style with `StyleSheet` + a single `src/theme.ts`; animate with `react-native-reanimated`.

---

## 1. Design tokens (`src/theme.ts`)

```ts
export const colors = {
  green: '#5ADB1F',        // primary — bright leaf green (sign-in background, mic, active tab)
  greenPale: '#F1FCE6',    // app background on main screens
  greenMuted: '#C9EFB0',   // disabled / busy mic fill
  yolk: '#FFC21A',         // secondary — egg-yolk yellow (logo tile, avatar, Submit)
  yolkLight: '#FFE27A',    // outer recording ring
  yolkPale: '#FFE7A0',     // loading button fill, busy mic capsule
  ink: '#111111',          // all outlines, text, hard shadows
  inkSoft: '#333333',      // secondary text
  inkMuted: '#3A3A3A',     // inactive tab label
  placeholder: '#6B6B6B',
  disabled: '#E4E6DC',     // disabled button fill
  disabledText: '#4A4A4A',
  white: '#FFFFFF',
  card: '#FFFDF4',         // sign-in card
};

export const border = { thin: 2, base: 2.5, thick: 3, logo: 3.5 };
export const radius = { input: 16, button: 16, card: 26, logoSmall: 12, logoLarge: 34, pill: 999 };

// Hard, un-blurred offset shadows (use the `boxShadow` style prop, New Architecture)
export const shadow = {
  sm: '4px 4px 0px #111111',   // buttons
  md: '6px 6px 0px #111111',   // mic, sign-in card
  lg: '7px 7px 0px #111111',   // big logo tile
  pressed: '2px 2px 0px #111111',
};

export const fonts = {
  display: 'BricolageGrotesque_800ExtraBold', // headings, wordmark
  body: 'Figtree_400Regular',
  bodyMedium: 'Figtree_500Medium',
  bodySemi: 'Figtree_600SemiBold',
  bodyBold: 'Figtree_700Bold',
};
// Load via @expo-google-fonts/bricolage-grotesque and @expo-google-fonts/figtree
```

Rules:
- Never put white text on green or yellow. Text is always `ink` (black).
- Every interactive surface has a black outline (`border.base`) and, when enabled, a hard offset shadow.
- Touch targets ≥ 44 px. Buttons are 56 px tall.
- Screen horizontal padding: 24 px.

---

## 2. Logo

Yolk-yellow rounded square with black outline; inside, a leaf (green fill, black stroke) with a diagonal black midrib. SVG (viewBox 0 0 64 64), use with `react-native-svg`:

```
<Path d="M12 52 C12 26 28 12 54 10 C54 36 38 52 12 52 Z" fill="#5ADB1F" stroke="#111111" strokeWidth={4.5} strokeLinejoin="round" />
<Path d="M12 52 L38 26" stroke="#111111" strokeWidth={4.5} strokeLinecap="round" />
```

Sizes: large tile 124 × 124 (radius 34, border 3.5, shadow lg, icon 78) on sign-in; small tile 38 × 38 (radius 12, border 2.5, icon 24) in headers. Wordmark "Stayfit" in display font.

---

## 3. Navigation

```
SignIn (no tabs)
  └─ after Google sign-in → Tabs
        ├─ Home      (mic icon)
        └─ Analysis  (bar-chart icon)
```

Custom bottom tab bar: height 78, white, top border 2.5 black, two equal columns. Each tab = icon above 13 px label. Active tab: icon sits inside a 58 × 32 green pill with 2 px black border; label bold `ink`. Inactive: no pill, label semibold `inkMuted`.

---

## 4. Screens

### 4.1 Sign in
- Full-screen `green` background; padding 32 top / 24 sides / 36 bottom.
- Decorative circles (absolute, black 3 px outline): yolk circle 280 px at top-right (top −90, right −110); hollow circle 150 px at left (top 250, left −70); small yolk dot 22 px (top 120, left 46).
- Centered block: large logo tile → "Stayfit" (display, 64 px, letter-spacing −3%) → tagline "Speak it. Track it. Stay fit." (18 px, semibold) — tagline is placeholder copy.
- Bottom card: `card` fill, 3 px black border, radius 26, shadow md, padding 22/20/20, gap 14:
  - "Welcome" (display, 26 px)
  - "Sign in to start your first voice check-in." (15 px, inkSoft)
  - Google button: 58 px tall, white, 2.5 px border, radius 16, shadow sm, Google "G" mark + "Continue with Google" (17 px bold). Use Google's official G logo asset in the real app.
  - Fine print, centered 12.5 px: "By continuing you agree to our Terms and Privacy Policy." (links underlined)

### 4.2 Home tab (one screen, five states)
Background `greenPale`. Padding 22 top / 24 sides / 18 bottom. Vertical layout:

1. **Header row**: small logo tile + "Stayfit" (display 22 px) on the left; avatar on the right (40 px circle, yolk fill, 2.5 px border, user's initial, 16 px bold).
2. **Greeting** (22 px below header): "Hello {firstName}!" (display 38 px, line-height 1.05, letter-spacing −3%) and "Hold the mic and tell me how your day went." (16 px, inkSoft). `firstName` comes from the Google profile.
3. **Mic area** (flex: 1, centered): a 224 × 224 touch area containing a 168 px mic disk; status label 14 px below.
4. **Transcript**: label "TRANSCRIPT" (13 px bold, uppercase, letter-spacing 0.08em); multiline `TextInput` 116 px tall, white, 2.5 px border, radius 16, padding 12/14, 16 px text, line-height 1.45, placeholder "Your words will appear here".
5. **Submit button** (16 px below): full width, 56 px.

Mic disk: 168 px circle, 3 px black border, mic icon 68 px (black stroke 2, capsule filled yolk).

| State | Mic disk | Under-mic label | Transcript box | Submit button |
|---|---|---|---|---|
| **Idle** | green, shadow md | "Hold to talk" (15 px bold) | empty, not editable, placeholder | disabled: `disabled` fill, `disabledText`, no shadow |
| **Recording** (finger down) | green, shadow pressed, translated (4,4) — looks pushed in; two rings behind it: outer 224 px `yolkLight` solid border, inner 188 px `yolk` dashed border; outer ring pulses (scale 0.94↔1.03, 1.2 s loop) | black pill (white 14 px bold text): pulsing yolk dot + "Recording 0:07 · release to stop" (live timer m:ss) | empty, not editable | disabled |
| **Transcribing** (after release) | `greenMuted` fill, capsule `yolkPale`, shadow pressed; mic not pressable | "Got it! Transcribing…" | not editable; centered overlay: 18 px spinner + "Turning your voice into text…" (15 px semibold, inkSoft) | loading: `yolkPale` fill, no shadow, 16 px spinner + "Generating transcript…" |
| **Ready** | green, shadow md | "Hold to re-record" | filled with transcript, **editable**; "✎ Tap to edit" hint right of the label (13 px semibold) | enabled: `yolk` fill, shadow sm, "Submit" (17 px bold) |
| **Sending / Sent** | as Busy / Idle | "Hold to talk" | not editable | "Sending…" with spinner (yolk) → "✓ Sent to your coach" (green fill, no shadow) for ~2 s → back to Idle with empty box |

Spinner: 16–18 px circle, 2.5 px black border with transparent top, rotating 0.9 s linear loop.

### 4.3 Analysis tab
Background `greenPale`, same header and tab bar as Home. Content scrolls; padding 22 / 24 / 20.

1. **Title row** (18 px below header): "Analysis" (display 36 px) with the date line under it (15 px semibold, inkSoft). On the right, the **calendar button**: 46 px tall, white, 2.5 px border, radius 14, shadow 3px 3px 0 ink, calendar icon (yolk fill) + date "3 Dec" (15 px bold).
2. **Day total card** (16 px below): `green` fill, 3 px border, radius 22, shadow md, padding 16/18, gap 12.
   - Row: "TODAY'S TOTAL" (12 px bold, uppercase, letter-spacing 0.08em) left; "4 meals" (13 px semibold) right.
   - kcal number: display 46 px + "kcal" 17 px bold.
   - Split bar: 24 px tall, 2.5 px border, pill radius; segments sized by calories — Protein `ink` (white "P"), Carbs `yolk` ("C"), Fat `white` ("F"); 2.5 px black dividers; 11 px extra-bold letters.
   - Three boxes in a row (gap 8): white, 2 px border, radius 14, padding 8/10 — swatch + name (12 px bold), grams (20 px extra-bold), "14% of kcal" (12 px semibold, inkMuted).
3. **"MEALS"** label (13 px bold uppercase), 22 px above, 10 px below.
4. **Meal cards** (gap 10): white, 2.5 px border, radius 16, padding 11/14. Row 1: food (16 px bold) left, "330 kcal" (15 px extra-bold) right. Row 2: clock icon + time (13 px semibold, inkSoft) left; tags right — P (black fill, white text), C (yolk + 1.5 px border), F (white + 1.5 px border), 12 px bold, pill radius.
5. **No meals**: dashed box (2.5 px dashed ink, radius 16, padding 22/16), centered "No meals logged on this day." (15 px semibold, inkSoft). Split bar hidden; totals show 0.

**Calendar sheet**: backdrop `rgba(17,17,17,0.45)` over the whole screen including the tab bar. Sheet: `card` fill, 3 px top border, top radius 26, padding 18/20/26, gap 14.
- Header: 44 × 44 prev/next buttons (white, 2.5 px border, radius 12, chevrons) around the month title (display 22 px). Next is 35% opacity when disabled.
- Weekday row Mon…Sun (12 px bold, inkSoft).
- Day grid 7 columns, 44 × 44 circular day buttons (15 px): today = `yolk` fill + 2.5 px black ring; selected = `green` fill + 2.5 px border, extra-bold; future = `#9A9A92`, disabled; 5 px black dot under days with meals.
- Footer: legend dot + "Meals logged" (13 px) left; **Today** button right (44 px tall, yolk, 2.5 px border, radius 14, shadow 3px).

---

## 5. Behaviour

- **Hold-to-record**: `Pressable` `onPressIn` → start recording (request mic permission first time); `onPressOut` → stop recording. Releasing ends it; there is no tap-to-toggle. Ignore presses while Transcribing or Sending. Give a light haptic on start and stop (`expo-haptics`).
- **Recording**: `expo-audio`. Show a live m:ss timer while held.
- **Transcription**: on release, upload the audio to the backend; the backend returns English text. Show the Transcribing state until the response arrives; then Ready with the text in the box. On error, return to Idle and show a short error message under the mic.
- **Submit**: enabled only in Ready with non-empty (trimmed) text. POST the (possibly edited) transcript to the backend. Show Sending → Sent → reset to Idle.
- **Auth**: `@react-native-google-signin/google-signin`. After sign-in go to Tabs; persist the session so returning users skip Sign in.

Backend endpoints are TBD — keep them in one `src/api.ts` with placeholder URLs.

## 6. Accessibility
- Mic: `accessibilityRole="button"`, label "Hold to record", state `{ busy }` while transcribing.
- Icon-only elements get `accessibilityLabel`; decorative shapes are `accessible={false}`.
- Text contrast: all text is black on green / yellow / white / pale green.
