import type { FoodLogEntry } from '../api/client';

export type Macro = 'protein' | 'carbs' | 'fat';

export type DayTotals = {
  count: number;
  kcal: number;
  grams: Record<Macro, number>;
  /** Calories from each macro (protein ×4, carbs ×4, fat ×9), for the split bar. */
  kcalFrom: Record<Macro, number>;
  /** Share of macro calories, whole numbers adding up to 100; null when there is nothing. */
  percent: Record<Macro, number> | null;
};

/** Sums one day's foods for the total card (BEHAVIOR.md §5.2). */
export function dayTotals(foods: FoodLogEntry[]): DayTotals {
  const sum = (pick: (f: FoodLogEntry) => number) => foods.reduce((n, f) => n + pick(f), 0);
  const protein = sum((f) => f.protein_g);
  const carbs = sum((f) => f.carbs_g);
  const fat = sum((f) => f.fats_g);
  const kcalFrom = { protein: protein * 4, carbs: carbs * 4, fat: fat * 9 };
  const macroKcal = kcalFrom.protein + kcalFrom.carbs + kcalFrom.fat;

  let percent: DayTotals['percent'] = null;
  if (macroKcal > 0) {
    const p = Math.round((kcalFrom.protein / macroKcal) * 100);
    const c = Math.min(Math.round((kcalFrom.carbs / macroKcal) * 100), 100 - p);
    percent = { protein: p, carbs: c, fat: 100 - p - c }; // rounding leftover goes to fat
  }

  return {
    count: foods.length,
    kcal: Math.round(sum((f) => f.calories)),
    grams: { protein: Math.round(protein), carbs: Math.round(carbs), fat: Math.round(fat) },
    kcalFrom,
    percent,
  };
}

/** 1680 → "1,680". */
export const formatKcal = (n: number) => String(Math.round(n)).replace(/\B(?=(\d{3})+(?!\d))/g, ',');

/** As the user said it: "2 badi katori", "168 g", "0.5 plate". */
export const formatQuantity = (food: FoodLogEntry) =>
  `${Number(food.quantity.toFixed(2))} ${food.unit}`;
