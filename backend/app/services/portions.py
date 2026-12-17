"""Turn an amount as said ("2 badi katori", "168 g") into grams or ml."""

from dataclasses import dataclass
from typing import Literal

from app.models import EverydayUnit

ChartUnit = Literal["g", "ml"]
UnitKind = Literal["utensil", "count", "always_estimate"]

# Weight and volume measures: (factor to g or ml, which of the two).
METRIC_UNITS: dict[str, tuple[float, ChartUnit]] = {
    "mg": (0.001, "g"),
    "g": (1, "g"),
    "kg": (1000, "g"),
    "oz": (28.35, "g"),
    "lb": (453.59, "g"),
    "ml": (1, "ml"),
    "l": (1000, "ml"),
    "fl oz": (29.57, "ml"),
}

# Common ways of saying a measure, for when Claude leaves metric_unit empty.
METRIC_WORDS: dict[str, str] = {
    **{w: "g" for w in ("g", "gm", "gms", "gram", "grams", "gramme", "grammes")},
    **{w: "kg" for w in ("kg", "kgs", "kilo", "kilos", "kilogram", "kilograms")},
    **{w: "ml" for w in ("ml", "mls", "millilitre", "millilitres", "milliliter", "milliliters")},
    **{w: "l" for w in ("l", "litre", "litres", "liter", "liters", "ltr")},
}


@dataclass(frozen=True)
class UnitInfo:
    """A standard everyday unit as plain data, safe to keep in graph state."""

    name: str
    kind: UnitKind
    ml_per_unit: float | None = None
    grams_per_unit: float | None = None

    @classmethod
    def of(cls, unit: EverydayUnit) -> "UnitInfo":
        return cls(unit.name, unit.kind, unit.ml_per_unit, unit.grams_per_unit)


def normalize_alias(unit_said: str) -> str:
    """The lookup key for a unit as said: lowercase, single-spaced."""
    return " ".join(unit_said.lower().split())


def metric_code(unit_said: str, metric_unit: str | None) -> str | None:
    """The measure's code (g, kg, ml...), or None for an everyday unit."""
    return metric_unit or METRIC_WORDS.get(normalize_alias(unit_said))


def metric_amount(quantity: float, metric_unit: str) -> tuple[float, ChartUnit]:
    """168 g → (168, g); 0.5 l → (500, ml); 1 lb → (453.59, g)."""
    factor, unit = METRIC_UNITS[metric_unit]
    return round(quantity * factor, 2), unit


def utensil_amount(unit: UnitInfo, food_unit: ChartUnit) -> float:
    """What one utensil holds of a food: its ml for a liquid, its grams for a solid."""
    amount = unit.ml_per_unit if food_unit == "ml" else unit.grams_per_unit
    if amount is None:
        raise ValueError(f"{unit.kind} unit has no fixed amount")
    return amount
