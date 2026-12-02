"""Parser tests against the real USDA fixtures in tests/fixtures/usda (no network).

Expected values are copied from the fixture files. Synthetic changes are made
on fresh copies (load_fixture returns a new object on each call).
"""

import pytest

from backend.services.macro_calculator import Per100g
from backend.services.usda import (
    KJ_PER_KCAL,
    SearchPage,
    UsdaFood,
    UsdaNotFound,
    UsdaRateLimited,
    UsdaUnsupportedFood,
    UsdaUpstreamError,
    _detail_nutrients,
    extract_macros,
    parse_food_detail,
    parse_foods_batch,
    parse_search_response,
)

# fdcId: (dataType, description, kcal, protein, carbs, fat, energy_source)
EXPECTED_DETAILS = {
    172963: ("SR Legacy", "Chicken breast, oven-roasted, fat-free, sliced",
             79.0, 16.79, 2.17, 0.39, "1008"),
    174608: ("SR Legacy", "Chicken breast, roll, oven-roasted",
             134.0, 14.59, 1.79, 7.65, "1008"),
    2705964: ("Survey (FNDDS)", "Chicken breast, rotisserie, skin not eaten",
              144.0, 28.0, 0.0, 3.57, "1008"),
    2708008: ("Survey (FNDDS)", "Dessert pizza", 204.0, 1.84, 32.4, 7.53, "1008"),
    2708507: ("Survey (FNDDS)", "Mexican pizza", 249.0, 15.5, 15.3, 13.9, "1008"),
    2708990: ("Survey (FNDDS)", "Beans and white rice", 164.0, 6.5, 25.2, 4.21, "1008"),
    2709643: ("Survey (FNDDS)", "Broccoli, raw", 39.0, 2.57, 6.27, 0.34, "1008"),
    2709656: ("Survey (FNDDS)", "Fried broccoli", 223.0, 4.28, 22.4, 12.9, "1008"),
    2759004: ("Foundation", "Lunchmeat, chicken breast, sliced",
              100.296, 16.4375, 3.1015, 2.46, "2047"),
    2779250: ("Foundation", "Rice, white, puffed", 370.83, 6.9375, 83.5875, 0.97, "2047"),
}

GROUP_HEADER_IDS = {2039, 2042, 2043, 2044, 2045, 2046}


# --- helpers -------------------------------------------------------------------


def detail_ids(food):
    return {e["nutrient"]["id"] for e in food["foodNutrients"]}


def drop_detail(food, *ids):
    food["foodNutrients"] = [e for e in food["foodNutrients"] if e["nutrient"]["id"] not in ids]
    return food


def detail_entry(food, nutrient_id):
    (entry,) = [e for e in food["foodNutrients"] if e["nutrient"]["id"] == nutrient_id]
    return entry


def search_food(payload, fdc_id):
    (food,) = [f for f in payload["foods"] if f["fdcId"] == fdc_id]
    return food


def search_result(page: SearchPage, fdc_id) -> UsdaFood:
    (food,) = [r for r in page.results if r.fdc_id == fdc_id]
    return food


def drop_search(food, *ids):
    food["foodNutrients"] = [e for e in food["foodNutrients"] if e["nutrientId"] not in ids]


# --- detail fixtures -----------------------------------------------------------


def test_expected_table_covers_every_detail_fixture(usda_fixture_dir):
    on_disk = {int(p.stem.removeprefix("food_")) for p in usda_fixture_dir.glob("food_*.json")}
    assert on_disk == set(EXPECTED_DETAILS)


@pytest.mark.parametrize("fdc_id", sorted(EXPECTED_DETAILS))
def test_parse_food_detail_matches_fixture(load_fixture, fdc_id):
    data_type, description, kcal, protein, carbs, fat, source = EXPECTED_DETAILS[fdc_id]
    food = parse_food_detail(load_fixture(f"food_{fdc_id}.json"))

    assert food == UsdaFood(
        fdc_id=fdc_id,
        description=description,
        data_type=data_type,
        per100=Per100g(kcal=kcal, protein_g=protein, carbs_g=carbs, fat_g=fat,
                       energy_source=source, basis_unit="g"),
    )
    assert food.missing == ()
    assert food.estimated is False
    for value in (food.per100.kcal, food.per100.protein_g, food.per100.carbs_g, food.per100.fat_g):
        assert type(value) is float


def test_zero_carbs_stay_zero_not_missing(load_fixture):
    food = parse_food_detail(load_fixture("food_2705964.json"))
    assert food.per100.carbs_g == 0.0
    assert "carbs_g" not in food.missing


def test_int_amounts_become_float(load_fixture):
    raw = load_fixture("food_2705964.json")
    assert type(detail_entry(raw, 1008)["amount"]) is int  # 144 in the JSON
    assert type(parse_food_detail(raw).per100.kcal) is float


@pytest.mark.parametrize("fdc_id", [172963, 174608, 2759004, 2779250])
def test_group_header_rows_are_skipped(load_fixture, fdc_id):
    raw = load_fixture(f"food_{fdc_id}.json")
    headers = [e for e in raw["foodNutrients"] if "amount" not in e]
    assert headers, "fixture should contain group-header rows"
    assert {e["nutrient"]["id"] for e in headers} <= GROUP_HEADER_IDS
    assert not GROUP_HEADER_IDS & set(_detail_nutrients(raw["foodNutrients"]))


def test_duplicate_nutrient_first_usable_entry_wins(load_fixture):
    raw = load_fixture("food_2709643.json")
    duplicate = {**detail_entry(raw, 1003), "amount": 99.0}
    raw["foodNutrients"].append(duplicate)
    assert parse_food_detail(raw).per100.protein_g == 2.57


# --- energy fallbacks ----------------------------------------------------------


@pytest.mark.parametrize("fdc_id, kcal", [(2759004, 100.296), (2779250, 370.83)])
def test_foundation_without_1008_uses_2047(load_fixture, fdc_id, kcal):
    raw = load_fixture(f"food_{fdc_id}.json")
    assert 1008 not in detail_ids(raw) and 2048 not in detail_ids(raw)

    food = parse_food_detail(raw)
    assert food.per100.kcal == kcal
    assert food.per100.energy_source == "2047"
    assert food.estimated is False  # 2047 is a USDA-published value


@pytest.mark.parametrize("fdc_id, kj", [(174608, 562.0), (172963, 332.0)])
def test_sr_legacy_kj_fallback_when_kcal_sources_missing(load_fixture, fdc_id, kj):
    raw = load_fixture(f"food_{fdc_id}.json")
    assert detail_entry(raw, 1062)["amount"] == kj
    assert not {2047, 2048} & detail_ids(raw)

    food = parse_food_detail(drop_detail(raw, 1008))
    assert food.per100.kcal == pytest.approx(kj / KJ_PER_KCAL)
    assert food.per100.energy_source == "kJ"
    assert food.estimated is True
    assert food.missing == ()


def test_kj_fallback_values(load_fixture):
    roll = parse_food_detail(drop_detail(load_fixture("food_174608.json"), 1008))
    sliced = parse_food_detail(drop_detail(load_fixture("food_172963.json"), 1008))
    assert roll.per100.kcal == pytest.approx(134.32, abs=0.01)
    assert sliced.per100.kcal == pytest.approx(79.35, abs=0.01)


def test_2048_beats_2047(load_fixture):
    raw = load_fixture("food_2779250.json")
    raw["foodNutrients"].append({
        "type": "FoodNutrient",
        "nutrient": {"id": 2048, "number": "958", "name": "Energy (Atwater Specific Factors)",
                     "rank": 290, "unitName": "kcal"},
        "amount": 365.0,
    })
    food = parse_food_detail(raw)
    assert food.per100.kcal == 365.0
    assert food.per100.energy_source == "2048"
    assert food.estimated is False


def test_1008_beats_kj(load_fixture):
    food = parse_food_detail(load_fixture("food_174608.json"))
    assert food.per100.kcal == 134.0
    assert food.per100.energy_source == "1008"


def test_atwater_computed_from_macros(load_fixture):
    # 4 * 6.9375 + 4 * 83.5875 + 9 * 0.97 = 370.83, the same as USDA's 2047.
    food = parse_food_detail(drop_detail(load_fixture("food_2779250.json"), 2047))
    assert food.per100.kcal == pytest.approx(370.83)
    assert food.per100.energy_source == "atwater_computed"
    assert food.estimated is True


def test_no_energy_and_missing_fat_gives_none(load_fixture):
    food = parse_food_detail(drop_detail(load_fixture("food_2779250.json"), 2047, 1004))
    assert food.per100.kcal is None
    assert food.per100.fat_g is None
    assert food.per100.energy_source == "none"
    assert food.missing == ("kcal", "fat_g")
    assert food.estimated is False
    assert food.per100.protein_g == 6.9375  # the known values survive


def test_wrong_unit_skips_that_source(load_fixture):
    raw = load_fixture("food_174608.json")
    detail_entry(raw, 1008)["nutrient"]["unitName"] = "kJ"
    food = parse_food_detail(raw)
    assert food.per100.energy_source == "kJ"  # fell through to 1062
    assert food.per100.kcal == pytest.approx(562.0 / KJ_PER_KCAL)


def test_extract_macros_of_nothing():
    assert extract_macros({}) == Per100g(None, None, None, None, energy_source="none")


# --- carbs and fat fallbacks (real search data, Foundation 747447) -------------


def test_carbs_1005_beats_1050(load_fixture):
    raw = load_fixture("search_broccoli.json")
    nutrient_ids = {e["nutrientId"] for e in search_food(raw, 747447)["foodNutrients"]}
    assert {1005, 1050} <= nutrient_ids
    assert search_result(parse_search_response(raw), 747447).per100.carbs_g == 6.27


def test_carbs_fall_back_to_1050(load_fixture):
    raw = load_fixture("search_broccoli.json")
    drop_search(search_food(raw, 747447), 1005)
    assert search_result(parse_search_response(raw), 747447).per100.carbs_g == 3.8


def test_fat_1004_beats_1085(load_fixture):
    raw = load_fixture("search_broccoli.json")
    assert search_result(parse_search_response(raw), 747447).per100.fat_g == 0.34


def test_fat_falls_back_to_1085(load_fixture):
    raw = load_fixture("search_broccoli.json")
    drop_search(search_food(raw, 747447), 1004)
    assert search_result(parse_search_response(raw), 747447).per100.fat_g == 0.07


# --- search parsing ------------------------------------------------------------


@pytest.mark.parametrize("name, ids, total_hits, total_pages", [
    ("search_broccoli.json", [2709656, 2709643, 2706738, 747447, 170379], 260, 52),
    ("search_chicken_breast.json", [2759004, 2705964, 171515, 174608, 2705963], 886, 178),
    ("search_chicken_breast_roasted_sr_legacy.json",
     [174608, 172963, 171075, 171477, 171515], 1002, 201),
    ("search_pizza.json", [2708008, 2708507, 2708686, 172041, 173280], 181, 37),
    ("search_white_rice.json", [2708990, 2779250, 2708422, 2708994, 2708993], 1185, 237),
])
def test_parse_search_response(load_fixture, name, ids, total_hits, total_pages):
    page = parse_search_response(load_fixture(name))
    assert [r.fdc_id for r in page.results] == ids  # USDA's order, no re-ranking
    assert (page.page, page.total_hits, page.total_pages) == (1, total_hits, total_pages)
    for r in page.results:
        assert r.per100.kcal is not None and r.missing == ()


def test_search_upper_case_units_parse(load_fixture):
    raw = load_fixture("search_broccoli.json")
    units = {e["nutrientId"]: e["unitName"] for e in search_food(raw, 747447)["foodNutrients"]}
    assert (units[1008], units[1003], units[1062]) == ("KCAL", "G", "kJ")

    food = search_result(parse_search_response(raw), 747447)
    assert food.data_type == "Foundation"
    assert food.per100.kcal == 31.0
    assert food.per100.energy_source == "1008"
    assert food.per100.protein_g == 2.57


def test_search_foundation_without_1008_uses_2047(load_fixture):
    food = search_result(parse_search_response(load_fixture("search_white_rice.json")), 2779250)
    assert (food.per100.kcal, food.per100.energy_source) == (371.0, "2047")


# --- search vs detail (why the food cache is never seeded from search) ---------


@pytest.mark.parametrize("search_file, fdc_id, field, search_value, detail_value", [
    ("search_white_rice.json", 2779250, "kcal", 371.0, 370.83),
    ("search_white_rice.json", 2779250, "protein_g", 6.94, 6.9375),
    ("search_chicken_breast.json", 2705964, "protein_g", 28.04, 28.0),
    ("search_chicken_breast_roasted_sr_legacy.json", 174608, "protein_g", 14.6, 14.59),
])
def test_search_values_differ_from_detail(load_fixture, search_file, fdc_id, field,
                                          search_value, detail_value):
    from_search = search_result(parse_search_response(load_fixture(search_file)), fdc_id)
    from_detail = parse_food_detail(load_fixture(f"food_{fdc_id}.json"))
    assert getattr(from_search.per100, field) == search_value
    assert getattr(from_detail.per100, field) == detail_value
    assert from_search != from_detail


def test_batch_equals_detail(load_fixture):
    batch = parse_foods_batch(load_fixture("foods_batch.json"))
    assert len(batch) == 8
    for food in batch:
        assert food == parse_food_detail(load_fixture(f"food_{food.fdc_id}.json"))


# --- malformed input -----------------------------------------------------------


@pytest.mark.parametrize("payload", [
    None, [], {}, {"foods": "x", "totalHits": 1, "currentPage": 1, "totalPages": 1},
    {"foods": [], "currentPage": 1, "totalPages": 1},
    {"foods": [], "totalHits": "5", "currentPage": 1, "totalPages": 1},
    {"foods": [], "totalHits": 5, "currentPage": True, "totalPages": 1},
])
def test_search_bad_shape_raises(payload):
    with pytest.raises(UsdaUpstreamError):
        parse_search_response(payload)


@pytest.mark.parametrize("change", [
    lambda f: f.pop("fdcId"),
    lambda f: f.update(fdcId="2709643"),
    lambda f: f.update(fdcId=0),
    lambda f: f.pop("description"),
    lambda f: f.pop("dataType"),
    lambda f: f.update(foodNutrients=None),
])
def test_detail_bad_shape_raises(load_fixture, change):
    raw = load_fixture("food_2709643.json")
    change(raw)
    with pytest.raises(UsdaUpstreamError):
        parse_food_detail(raw)


def test_detail_not_a_dict_raises():
    with pytest.raises(UsdaUpstreamError):
        parse_food_detail([])


def test_batch_not_a_list_raises(load_fixture):
    with pytest.raises(UsdaUpstreamError):
        parse_foods_batch(load_fixture("food_2709643.json"))


def test_branded_detail_is_unsupported(load_fixture):
    raw = load_fixture("food_2709643.json")
    raw["dataType"] = "Branded"
    with pytest.raises(UsdaUnsupportedFood, match="2709643"):
        parse_food_detail(raw)


def test_search_skips_unsupported_and_malformed_foods(load_fixture):
    raw = load_fixture("search_broccoli.json")
    search_food(raw, 2706738)["dataType"] = "Branded"
    del search_food(raw, 170379)["fdcId"]
    page = parse_search_response(raw)
    assert [r.fdc_id for r in page.results] == [2709656, 2709643, 747447]


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), True, "2.57", -1.0, None])
def test_unusable_amount_counts_as_missing(load_fixture, bad):
    raw = load_fixture("food_2709643.json")
    detail_entry(raw, 1003)["amount"] = bad
    food = parse_food_detail(raw)
    assert food.per100.protein_g is None
    assert food.missing == ("protein_g",)
    assert food.per100.kcal == 39.0  # 1008 is still there


def test_exception_messages():
    assert str(UsdaNotFound([1, 2])) == "USDA food not found: fdcId 1, 2"
    assert UsdaNotFound([1, 2]).fdc_ids == (1, 2)
    assert UsdaRateLimited(120).retry_after == 120
