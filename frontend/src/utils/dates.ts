// Calendar days are plain YYYY-MM-DD keys in the phone's local time.

const pad = (n: number) => String(n).padStart(2, '0');
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const MONTHS_LONG = [
  'January', 'February', 'March', 'April', 'May', 'June',
  'July', 'August', 'September', 'October', 'November', 'December',
];

export type Month = { year: number; month: number }; // month: 0-11

export const toDateKey = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;

export const todayKey = () => toDateKey(new Date());

export function fromDateKey(key: string): Date {
  const [y, m, d] = key.split('-').map(Number);
  return new Date(y, m - 1, d);
}

export const monthOf = (key: string): Month => {
  const d = fromDateKey(key);
  return { year: d.getFullYear(), month: d.getMonth() };
};

/** API month parameter, e.g. "2026-12". */
export const monthParam = ({ year, month }: Month) => `${year}-${pad(month + 1)}`;

export const addMonths = ({ year, month }: Month, n: number): Month => {
  const d = new Date(year, month + n, 1);
  return { year: d.getFullYear(), month: d.getMonth() };
};

export const compareMonths = (a: Month, b: Month) => a.year - b.year || a.month - b.month;

export const monthTitle = ({ year, month }: Month) => `${MONTHS_LONG[month]} ${year}`;

/** Day numbers laid out in weeks starting Monday; `null` pads the first week. */
export function monthGrid({ year, month }: Month): (number | null)[] {
  const leading = (new Date(year, month, 1).getDay() + 6) % 7;
  const days = new Date(year, month + 1, 0).getDate();
  return [...Array<null>(leading).fill(null), ...Array.from({ length: days }, (_, i) => i + 1)];
}

export const dayKey = ({ year, month }: Month, day: number) => `${year}-${pad(month + 1)}-${pad(day)}`;

/** "Today · Thu, 3 Dec", or "Wed, 2 Dec" (with the year when it isn't this year). */
export function dayLine(key: string, today: string): string {
  const d = fromDateKey(key);
  const year = d.getFullYear() === new Date().getFullYear() ? '' : ` ${d.getFullYear()}`;
  const label = `${WEEKDAYS[d.getDay()]}, ${d.getDate()} ${MONTHS[d.getMonth()]}${year}`;
  return key === today ? `Today · ${label}` : label;
}

/** "3 Dec" (with the year when it isn't this year). */
export function shortDate(key: string): string {
  const d = fromDateKey(key);
  const year = d.getFullYear() === new Date().getFullYear() ? '' : ` ${d.getFullYear()}`;
  return `${d.getDate()} ${MONTHS[d.getMonth()]}${year}`;
}

/** Spoken label for a calendar day, e.g. "3 December". */
export const dayName = ({ month }: Month, day: number) => `${day} ${MONTHS_LONG[month]}`;

/**
 * "8:15 AM" from an ISO time such as 2026-12-03T08:15:00+05:30: the clock time where it was
 * eaten, as stored, without converting to the phone's time zone.
 */
export function clockTime(iso: string): string {
  const [h, m] = iso.slice(11, 16).split(':').map(Number);
  return `${h % 12 || 12}:${pad(m)} ${h < 12 ? 'AM' : 'PM'}`;
}
