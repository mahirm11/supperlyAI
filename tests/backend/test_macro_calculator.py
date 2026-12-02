import math
from dataclasses import fields

import pytest

from backend.services.macro_calculator import (
    _NUTRIENTS,
    MAX_GRAMS,
    Macros,
    MealTotals,
    Per100g,
    meal_totals,
    round_for_display,
    scale,
)

# Illustrative values, not taken from a USDA record.
CHICKEN = Per100g(kcal=165, protein_g=31.0, carbs_g=0.0, fat_g=3.6)

# Per100g fields that describe the record rather than hold a nutrient amount.
PER100G_METADATA = {"energy_source", "basis_unit"}


# --- field consistency -------------------------------------------------------


def test_nutrient_names_match_macros_fields_in_order():
    assert tuple(f.name for f in fields(Macros)) == _NUTRIENTS


def test_nutrient_names_match_per100g_nutrient_fields_in_order():
    nutrient_fields = tuple(
        f.name for f in fields(Per100g) if f.name not in PER100G_METADATA
    )
    assert nutrient_fields == _NUTRIENTS


def assert_macros(actual: Macros, kcal, protein_g, carbs_g, fat_g):
    for name, expected in (
        ("kcal", kcal),
        ("protein_g", protein_g),
        ("carbs_g", carbs_g),
        ("fat_g", fat_g),
    ):
        value = getattr(actual, name)
        if expected is None:
            assert value is None, name
        else:
            assert value == pytest.approx(expected), name


# --- scale -------------------------------------------------------------------


def test_scale_150g_chicken():
    assert_macros(scale(CHICKEN, 150), 247.5, 46.5, 0.0, 5.4)


def test_scale_100g_is_identity():
    assert_macros(scale(CHICKEN, 100), 165, 31.0, 0.0, 3.6)


def test_scale_accepts_fractional_grams():
    assert_macros(scale(CHICKEN, 12.5), 20.625, 3.875, 0.0, 0.45)


def test_scale_keeps_none_as_none():
    partial = Per100g(kcal=None, protein_g=10.0, carbs_g=None, fat_g=2.0)
    assert_macros(scale(partial, 50), None, 5.0, None, 1.0)


@pytest.mark.parametrize(
    "grams",
    [0, 0.0, -1, MAX_GRAMS + 0.01, math.nan, math.inf, -math.inf, True, False, "100", None],
)
def test_scale_rejects_invalid_grams(grams):
    with pytest.raises(ValueError):
        scale(CHICKEN, grams)


def test_scale_allows_exactly_max_grams():
    assert scale(CHICKEN, MAX_GRAMS).kcal == pytest.approx(8250)


def test_scale_rejects_per_100ml_food():
    soda = Per100g(kcal=42, protein_g=0.0, carbs_g=10.6, fat_g=0.0, basis_unit="ml")
    with pytest.raises(ValueError):
        scale(soda, 330)


# --- meal_totals -------------------------------------------------------------


def test_meal_totals_example_meal():
    # Item values chosen to reproduce the example in CLAUDE.local.md.
    chicken = Macros(kcal=247.5, protein_g=46.5, carbs_g=0.0, fat_g=5.4)
    rice = Macros(kcal=195.0, protein_g=4.0, carbs_g=43.0, fat_g=0.4)
    broccoli = Macros(kcal=31.5, protein_g=2.1, carbs_g=6.3, fat_g=0.4)

    totals = meal_totals([chicken, rice, broccoli])

    assert totals.incomplete is False
    assert_macros(totals.macros, 474.0, 52.6, 49.3, 6.2)
    assert round_for_display(totals.macros) == Macros(474, 52.6, 49.3, 6.2)


def test_meal_totals_sums_unrounded_values():
    item = Macros(kcal=10.0, protein_g=0.45, carbs_g=0.0, fat_g=0.0)

    totals = meal_totals([item, item, item])

    assert totals.macros.protein_g == pytest.approx(1.35)
    assert round_for_display(totals.macros).protein_g == 1.4
    # Summing the rounded rows instead would give 0.5 * 3 = 1.5.
    rounded_row = round_for_display(item).protein_g
    assert rounded_row == 0.5
    assert rounded_row * 3 == pytest.approx(1.5)


def test_meal_totals_missing_nutrient_sets_incomplete_and_sums_known():
    items = [
        Macros(kcal=100.0, protein_g=None, carbs_g=10.0, fat_g=1.0),
        Macros(kcal=50.0, protein_g=5.0, carbs_g=5.0, fat_g=1.0),
    ]

    totals = meal_totals(items)

    assert totals.incomplete is True
    assert_macros(totals.macros, 150.0, 5.0, 15.0, 2.0)


def test_meal_totals_empty_meal_is_zero_and_complete():
    assert meal_totals([]) == MealTotals(macros=Macros(0.0, 0.0, 0.0, 0.0), incomplete=False)


def test_meal_totals_accepts_generator():
    totals = meal_totals(scale(CHICKEN, g) for g in (100, 50))
    assert totals.macros.kcal == pytest.approx(247.5)


# --- round_for_display -------------------------------------------------------


@pytest.mark.parametrize(
    "kcal, expected",
    [
        (246.5, 247),  # half-up; Python round() gives 246
        (247.5, 248),
        (246.4999, 246),
        (0.5, 1),
        (0.0, 0),
    ],
)
def test_round_kcal_half_up_to_int(kcal, expected):
    result = round_for_display(Macros(kcal=kcal, protein_g=0, carbs_g=0, fat_g=0)).kcal
    assert result == expected
    assert isinstance(result, int)


@pytest.mark.parametrize(
    "grams, expected",
    [
        (0.05, 0.1),
        (1.15, 1.2),  # float round(1.15, 1) gives 1.1
        (0.25, 0.3),  # banker's round(0.25, 1) gives 0.2
        (52.64, 52.6),
        (52.65, 52.7),
        (3.0, 3.0),
    ],
)
def test_round_macros_half_up_to_one_decimal(grams, expected):
    result = round_for_display(Macros(kcal=0, protein_g=grams, carbs_g=grams, fat_g=grams))
    assert result.protein_g == expected
    assert result.carbs_g == expected
    assert result.fat_g == expected


def test_round_keeps_none():
    assert round_for_display(Macros(None, None, None, None)) == Macros(None, None, None, None)


def test_round_normalizes_negative_zero():
    result = round_for_display(Macros(kcal=-0.0, protein_g=-0.0, carbs_g=-0.0, fat_g=-0.0))
    assert result == Macros(0, 0.0, 0.0, 0.0)
    assert math.copysign(1.0, result.protein_g) == 1.0
    assert math.copysign(1.0, result.kcal) == 1.0
