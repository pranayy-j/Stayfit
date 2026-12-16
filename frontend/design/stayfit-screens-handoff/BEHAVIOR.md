# Stayfit — Screen behaviour spec

What every button, input and screen state does. Pair this with:
- `DESIGN.md` — colours, fonts, sizes, shadows (the visual tokens).
- `design/screens/*.html` — one static HTML file per screen state. Open them in a browser; each is a 390 × 844 phone screen. They are **visual references only**: rebuild them in React Native, don't embed them.

| File | Screen / state |
|---|---|
| `01-sign-in.html` | Sign in |
| `02-home-idle.html` | Home — idle (nothing recorded yet) |
| `03-home-recording.html` | Home — finger held on mic |
| `04-home-transcribing.html` | Home — audio sent, waiting for transcript |
| `05-home-transcript-ready.html` | Home — transcript shown, editable, Submit enabled |
| `06-home-sent.html` | Home — submit succeeded |
| `07-analysis-today.html` | Analysis — today |
| `08-analysis-calendar-open.html` | Analysis — calendar sheet open |
| `09-analysis-previous-day.html` | Analysis — a past day with meals |
| `10-analysis-no-meals.html` | Analysis — a day with nothing logged |

The names, foods and numbers in the files are **sample data**. Everything real comes from the Google account and the backend.

---

## 0. App flow

```
App start
 ├─ signed in already? ──yes──► Tabs (Home tab selected)
 └─ no ──► Sign in ──success──► Tabs (Home tab selected)

Tabs (bottom bar, always visible on these screens)
 ├─ Home      — voice check-in
 └─ Analysis  — daily macros + calendar
```

- The Google session is stored on the device (secure storage), so a returning user skips Sign in.
- Android hardware back on the Tabs screen exits the app (it must **not** go back to Sign in).

---

## 1. Sign in screen (`01-sign-in.html`)

| Element | Does |
|---|---|
| **Continue with Google** button | Opens the Google sign-in sheet (`@react-native-google-signin/google-signin`). On success: send the Google ID token to the backend (`POST /auth/google`), store the session, then replace the stack with Tabs (no way back to Sign in). On cancel: stay on this screen, no error. On failure (no network, Google error): stay, show a short message under the button: "Couldn't sign you in. Try again." While the sheet is open or the request is running, the button is disabled and shows a small spinner. |
| **Terms** link | Opens the Terms page in the in-app browser. URL: `[TERMS_URL]`. |
| **Privacy Policy** link | Opens the Privacy page in the in-app browser. URL: `[PRIVACY_URL]`. |
| Logo, name, tagline, circles | Decoration only. Not tappable. |

Data kept after sign-in: user id, first name (for "Hello {firstName}!"), first letter of name (avatar), email, session token.

---

## 2. Bottom tab bar (Home and Analysis screens)

| Element | Does |
|---|---|
| **Home** tab | Switches to Home. The active tab shows its icon inside a green pill and a bold label. |
| **Analysis** tab | Switches to Analysis. Each time Analysis becomes visible, refresh the selected day's data (meals may have been added from Home). |
| Switching tabs mid-flow | Leaving Home while recording stops and **discards** the recording. Leaving while transcribing or sending lets the request finish in the background; the result is shown when the user comes back. |

## 3. Header (Home and Analysis)

| Element | Does |
|---|---|
| Small logo + "Stayfit" | Decoration. Not tappable. |
| **Avatar** circle (user's initial) | For now: not tappable. Later it can open a profile / sign-out menu. *(Suggestion: add "Sign out" here when a settings screen exists.)* For a premium user, a small "PREMIUM" label sits under the avatar. |

---

## 4. Home tab

Home is one screen that moves through these states:

```
Idle ──press & hold mic──► Recording ──release──► Transcribing ──transcript ok──► Ready
  ▲                            │                       │                        │  │
  │                 released < 1 s / cancelled          └── error ──► Idle       │  └─ hold mic ─► Recording (re-record)
  └──────────────────────── (back to Idle) ◄────────────────────────────────────┘
Ready ──Submit──► Sending ──ok──► Sent (≈2 s) ──► Idle (box cleared)
                      └──error──► Ready (text kept, error shown)
```

### 4.1 Greeting
"Hello {firstName}!" — first name from the Google profile. If no name, show "Hello there!".

Users without premium get **8 updates a day**, from midnight to midnight in their own timezone. Under the prompt line: "3/8 updates logged" (from `GET /v1/usage`, reloaded when Home comes into view, after each submit, and at the user's midnight). Hidden for premium users, who have no limit. Only stored updates count; a transcript rejected as not about eating doesn't. Submitting with no updates left shows "You've used today's updates. More after midnight." under Submit and keeps the text.

### 4.2 Mic button (big green circle)
**Hold-to-record. There is no tap-to-toggle.**

| Action | Result |
|---|---|
| **Finger goes down** (`onPressIn`) in Idle or Ready | 1. First time only: ask for microphone permission. 2. Light haptic. 3. Start recording (`expo-audio`). 4. Switch to **Recording**: mic looks pushed in, two yellow rings pulse behind it, the black pill shows "Recording 0:07 · release to stop" with a live m:ss timer. 5. In Ready, re-recording clears the old transcript. |
| **Finger lifts** (`onPressOut`) | Stop recording, light haptic. If the recording is **shorter than 1 second**: discard it, go back to Idle and show "Hold the mic a little longer" under the mic for 2 s. Otherwise: upload the audio and switch to **Transcribing**. |
| Finger slides off / app goes to background / phone call | Treat like lifting the finger: stop and continue normally (or discard if under 1 s). |
| **Maximum length** | Stop automatically at **2:00** and continue as if the finger lifted. *(Suggested limit — change if needed.)* |
| Pressing in **Transcribing** or **Sending** | Ignored. The mic shows a pale/disabled look. |
| Permission denied | Stay in Idle, show "Stayfit needs the microphone to hear you" with an **Open settings** text button that opens the phone's app settings. |

Label under the mic by state: Idle "Hold to talk" · Recording black pill with timer · Transcribing "Got it! Transcribing…" · Ready "Hold to add more" (whenever the box has text, typed or spoken; clearing it goes back to "Hold to talk") · Sent "Hold to talk".

Accessibility: role button, label "Hold to record", announce "Recording" / "Transcribing" changes.

### 4.3 Transcript box (multi-line text input)
| State | Behaviour |
|---|---|
| Idle | **Editable** — the user can type instead of (or before) talking. Placeholder "Type here, or hold the mic and talk". |
| Recording | Not editable; keeps any typed text. Pressing the mic closes the keyboard. |
| Transcribing | Not editable. Centered spinner + "Turning your voice into text…" over the box. |
| Ready | The transcript is **added after** any text already in the box (a space between). **Editable** — the user can fix words. A small "✎ Tap to edit" hint sits right of the "TRANSCRIPT" label whenever the box has text. Keyboard opens on tap; the screen scrolls so the box and Submit stay visible above the keyboard. |
| Sending / Sent | Not editable. |

### 4.4 Submit button
| State | Looks | Tappable? |
|---|---|---|
| Idle, text not empty (typed) | Yellow with black shadow, "Submit" | **Yes** |
| Idle with an empty box, Recording | Grey, "Submit" | No |
| Transcribing | Pale yellow, small spinner + "Generating transcript…" | No |
| Ready, text not empty | Yellow with black shadow, "Submit" | **Yes** |
| Ready, text cleared by user (only spaces) | Grey, "Submit" | No |
| Sending | Yellow, spinner + "Sending…" | No |
| Sent | Green, "✓ Sent to your coach" for ~2 s, then back to Idle with the box cleared | No |

**On tap (Idle or Ready, text not empty):** dismiss keyboard → **Sending** → `POST /entries` with the (possibly edited) transcript. Success → **Sent** → Idle. Error → back to **Ready** with the text kept and a short message under the button: "Couldn't send. Try again." Prevent double taps.

---

## 5. Analysis tab

Shows one day at a time. Opens on **today** every time the app starts.

### 5.1 Title row
| Element | Does |
|---|---|
| "Analysis" + date line | Date line: "Today · Thu, 3 Dec" for today; "Wed, 2 Dec" for other days (add the year if it isn't the current year). |
| **Calendar button** (white, calendar icon + selected date, e.g. "3 Dec") | Opens the **calendar sheet** (5.4) on the month of the selected day. |

### 5.2 Day total card (green)
Read-only, no buttons. Shows the **sum of all meals of the selected day**:
- "TODAY'S TOTAL" (today) or "DAY TOTAL" (other days), and "4 meals" / "1 meal" / "0 meals".
- Total kcal, large.
- Split bar: share of calories from Protein (P, black), Carbs (C, yellow), Fat (F, white). Calories: protein × 4, carbs × 4, fat × 9. Hide the bar when there are no meals.
- Three boxes: Protein / Carbs / Fat in grams and "% of kcal". Percentages are rounded and must add up to 100 (give the rounding leftover to fat).

### 5.3 Meals list
- One card per meal, **sorted by time, earliest first**. Card shows: food name, kcal, time (e.g. "8:15 AM"), and P / C / F grams as small tags.
- Cards are **not tappable** for now. *(Later: tap to edit or delete a meal.)*
- No meals that day → dashed box "No meals logged on this day."
- Pull down to refresh the selected day.
- Loading: show the card and list with grey placeholder blocks. Error: "Couldn't load this day." with a **Retry** button.

### 5.4 Calendar sheet (`08-analysis-calendar-open.html`)
Slides up from the bottom over a dark see-through backdrop.

| Element | Does |
|---|---|
| **‹ Previous month** | Shows the previous month. No lower limit (optional: stop at the user's sign-up month). |
| **› Next month** | Shows the next month. **Disabled** (faded) when the current month is shown — no future months. |
| Month title ("December 2026") | Label only. |
| Weekday row (Mon … Sun) | Label only. Weeks start on **Monday**. |
| **A past day or today** | Selects that day, closes the sheet, and loads that day on the Analysis screen. |
| **A future day** | Greyed out, not tappable. |
| Today's date | Yellow circle with black outline. |
| Selected date | Green circle with black outline. |
| Small black **dot** under a date | That day has at least one meal logged. Fetch these for the visible month (5.5). |
| **Today** button (yellow) | Selects today, closes the sheet. |
| Tapping the dark backdrop / Android back / swipe down | Closes the sheet without changing the day. |

### 5.5 Data the Analysis tab needs (suggested API)
```
GET /days/{YYYY-MM-DD}
→ { "date": "2026-12-03",
    "meals": [ { "id": "…", "time": "2026-12-03T08:15:00+05:30",
                 "food": "Poha and masala chai",
                 "kcal": 330, "protein_g": 7, "carbs_g": 55, "fat_g": 9 } ] }

GET /days?month=2026-12        (for the calendar dots)
→ { "logged_dates": ["2026-12-01", "2026-12-02", "2026-12-03"] }
```
Totals and percentages are worked out in the app from `meals`. Times are shown in the phone's time zone.

---

## 6. Other backend calls used above (suggested)
```
POST /auth/google        { idToken }                     → { token, user: { id, firstName, email } }
POST /transcribe         audio file (multipart, m4a)     → { text }            (English)
POST /entries            { text, recordedAt }            → { id }              (backend turns it into meals)
```
Keep every URL in one `src/api.ts`; endpoint names are placeholders until the backend exists.

## 7. Error and edge rules (all screens)
- No internet: show the short error message for that action; never crash or freeze a spinner forever. Time out requests after 30 s.
- Every button that starts a request is disabled until the request ends (no double sends).
- All touch targets are at least 44 × 44.
