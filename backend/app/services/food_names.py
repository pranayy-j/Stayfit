"""The names kept for a calorie-chart food, to find it by meaning (food_names)."""

from collections.abc import Iterable

# Names kept per food, its own included; FoodName.name holds 128 characters.
MAX_NAMES_PER_FOOD = 30
MAX_NAME_CHARS = 128


def clean_names(food: str, other_names: Iterable[str]) -> list[str]:
    """The food's own name first, then its other names: lowercase, single-spaced, unique."""
    names = dict.fromkeys(" ".join(n.lower().split())[:MAX_NAME_CHARS] for n in other_names)
    return [food, *[n for n in names if n and n != food]][:MAX_NAMES_PER_FOOD]
