"""Pure macro arithmetic for meal logging (standard library only, no I/O).

Nutrient inputs are per 100 g. Values stay unrounded through every calculation;
round only at the display/API boundary with ``round_for_display``.

The frontend mirrors this module (``frontend/src/services/nutrition.ts``) for
live totals, so the two must agree exactly:

* Scale as ``value * grams / 100`` (in that order).
* Sum meal totals left to right in item order with plain float addition
  (not ``math.fsum``), which gives the same IEEE result as a JS ``reduce``.
* Round half-up on the value's shortest decimal representation. Python's
  ``round()`` (half-to-even) and JS ``Math.round(x * 10) / 10`` (binary float
  error: 1.15 * 10 == 11.499...) both get this wrong. In TS, round via the
  decimal string, e.g. ``Number(Math.round(Number(x + "e1")) + "e-1")``.
  Inputs are never negative, so "half-up" and "half away from zero" coincide.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from numbers import Real
from typing import Literal

MAX_GRAMS = 5000

_NUTRIENTS = ("kcal", "protein_g", "carbs_g", "fat_g")


@dataclass(frozen=True)
class Per100g:
    """Nutrients per 100 g of a food. ``None`` means USDA has no value."""

    kcal: float | None
    protein_g: float | None
    carbs_g: float | None
    fat_g: float | None
    # Which USDA source gave kcal: "1008" | "2048" | "2047" | "kJ" | "atwater_computed",
    # or "none" when kcal is None.
    energy_source: str = "1008"
    # Branded foods can be per 100 ml; grams can't be applied to those.
    basis_unit: Literal["g", "ml"] = "g"


@dataclass(frozen=True)
class Macros:
    """Nutrients for an actual portion or meal. ``None`` means unknown."""

    kcal: float | None
    protein_g: float | None
    carbs_g: float | None
    fat_g: float | None


@dataclass(frozen=True)
class MealTotals:
    macros: Macros
    # True if any item lacked a nutrient; that total then covers known values only.
    incomplete: bool


def _validate_grams(grams: object) -> float:
    # bool is an int subclass; True must not silently mean 1 g.
    if isinstance(grams, bool) or not isinstance(grams, Real):
        raise ValueError(f"grams must be a number, got {type(grams).__name__}")
    value = float(grams)
    if not math.isfinite(value):
        raise ValueError("grams must be a finite number")
    if value <= 0:
        raise ValueError("grams must be greater than 0")
    if value > MAX_GRAMS:
        raise ValueError(f"grams must be at most {MAX_GRAMS}")
    return value


def scale(per_100: Per100g, grams: float) -> Macros:
    """Nutrients for ``grams`` of a food: ``value * grams / 100``.

    A missing (``None``) nutrient stays ``None``; it is never treated as 0.
    Raises ``ValueError`` for invalid grams or a per-100 ml food.
    """
    if per_100.basis_unit != "g":
        raise ValueError(
            f"cannot scale a per-100 {per_100.basis_unit} food by grams"
        )
    g = _validate_grams(grams)
    values = {}
    for name in _NUTRIENTS:
        v = getattr(per_100, name)
        values[name] = None if v is None else v * g / 100
    return Macros(**values)


def meal_totals(items: Iterable[Macros]) -> MealTotals:
    """Sum unrounded item values. An empty meal is all zeros, complete."""
    sums = dict.fromkeys(_NUTRIENTS, 0.0)
    incomplete = False
    for item in items:
        for name in _NUTRIENTS:
            v = getattr(item, name)
            if v is None:
                incomplete = True
            else:
                sums[name] = sums[name] + v
    return MealTotals(macros=Macros(**sums), incomplete=incomplete)


def _round_half_up(value: float | None, places: int) -> float | int | None:
    if value is None:
        return None
    # repr gives the shortest decimal string that round-trips, the same
    # digits JS prints, so 1.15 rounds as "1.15", not as 1.1499999...
    quantum = Decimal(1).scaleb(-places)
    rounded = Decimal(repr(float(value))).quantize(quantum, rounding=ROUND_HALF_UP)
    if places == 0:
        return int(rounded)  # int() also turns -0 into 0
    return float(rounded) + 0.0  # + 0.0 turns -0.0 into 0.0


def round_for_display(m: Macros) -> Macros:
    """kcal to a whole number (int), macros to 0.1 g, rounding half-up."""
    return Macros(
        kcal=_round_half_up(m.kcal, 0),
        protein_g=_round_half_up(m.protein_g, 1),
        carbs_g=_round_half_up(m.carbs_g, 1),
        fat_g=_round_half_up(m.fat_g, 1),
    )
