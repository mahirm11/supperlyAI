"""UsdaClient tests: respx mocks USDA, responses come from the real fixtures.

No network: respx's mock refuses any request that no route matches.
"""

import json
import logging

import httpx
import pytest
import respx

from backend.services.usda import (
    ALLOWED_DATA_TYPES,
    API_KEY_HEADER,
    BASE_URL,
    FOOD_TTL_S,
    MAX_FOODS_PER_CALL,
    MAX_QUERY_LEN,
    RETRY_DELAY_S,
    SEARCH_TTL_S,
    UsdaClient,
    UsdaError,
    UsdaNotFound,
    UsdaRateLimited,
    UsdaUnsupportedFood,
    UsdaUpstreamError,
)

pytestmark = pytest.mark.anyio

FAKE_KEY = "fake-usda-key-7f3a9c2e51b04d68"


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def sleeps():
    return []


@pytest.fixture
async def client(clock, sleeps):
    async def fake_sleep(seconds):
        sleeps.append(seconds)

    async with UsdaClient(FAKE_KEY, sleep=fake_sleep, timer=clock) as c:
        yield c


@pytest.fixture
def usda():
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as router:
        yield router


@pytest.fixture
def batch_responder(load_fixture):
    """A POST /foods side effect returning a clone of food_2709643 for each
    requested id, except ids in ``responder.skip``."""

    def respond(request):
        ids = json.loads(request.content)["fdcIds"]
        foods = []
        for fdc_id in ids:
            if fdc_id in respond.skip:
                continue
            food = load_fixture("food_2709643.json")
            food["fdcId"] = fdc_id
            foods.append(food)
        return httpx.Response(200, json=foods)

    respond.skip = set()
    return respond


def body(call):
    return json.loads(call.request.content)


def ok(load_fixture, name):
    return httpx.Response(200, json=load_fixture(name))


# --- requests ------------------------------------------------------------------


async def test_search_request(client, usda, load_fixture):
    route = usda.post("/foods/search").mock(return_value=ok(load_fixture, "search_broccoli.json"))

    page = await client.search("  broccoli \n")

    assert len(page.results) == 5
    request = route.calls.last.request
    assert json.loads(request.content) == {
        "query": "broccoli",
        "dataType": ["Foundation", "SR Legacy", "Survey (FNDDS)"],
        "pageSize": 5,
        "pageNumber": 1,
    }
    assert request.headers[API_KEY_HEADER] == FAKE_KEY
    assert "api_key" not in str(request.url)
    assert FAKE_KEY not in str(request.url)


async def test_get_food_request(client, usda, load_fixture):
    route = usda.get("/food/2779250").mock(return_value=ok(load_fixture, "food_2779250.json"))

    food = await client.get_food(2779250)

    assert food.per100.kcal == 370.83
    request = route.calls.last.request
    assert request.method == "GET"
    assert dict(request.url.params) == {"format": "full"}
    assert request.headers[API_KEY_HEADER] == FAKE_KEY
    assert FAKE_KEY not in str(request.url)


async def test_get_foods_request(client, usda, load_fixture):
    route = usda.post("/foods").mock(return_value=ok(load_fixture, "foods_batch.json"))
    ids = [2759004, 2705964, 2708990, 2779250, 2709656, 2709643, 2708008, 2708507]

    foods = await client.get_foods(ids)

    assert [f.fdc_id for f in foods] == ids
    assert body(route.calls.last) == {"fdcIds": ids, "format": "full"}
    assert route.calls.last.request.headers[API_KEY_HEADER] == FAKE_KEY


# --- search cache --------------------------------------------------------------


async def test_search_cache_normalizes_query(client, usda, load_fixture):
    route = usda.post("/foods/search").mock(return_value=ok(load_fixture, "search_broccoli.json"))

    first = await client.search("Broccoli ")
    second = await client.search("broccoli")

    assert route.call_count == 1
    assert second is first


async def test_search_cache_key_includes_page_and_page_size(client, usda, load_fixture):
    route = usda.post("/foods/search").mock(return_value=ok(load_fixture, "search_broccoli.json"))

    await client.search("broccoli")
    await client.search("broccoli", page=2)
    await client.search("broccoli", page_size=10)
    await client.search("broccoli", page=2)

    assert route.call_count == 3
    assert [body(c)["pageNumber"] for c in route.calls] == [1, 2, 1]
    assert [body(c)["pageSize"] for c in route.calls] == [5, 5, 10]


async def test_search_data_type_order_does_not_matter(client, usda, load_fixture):
    route = usda.post("/foods/search").mock(return_value=ok(load_fixture, "search_broccoli.json"))

    await client.search("broccoli", data_types=["SR Legacy", "Foundation"])
    await client.search("broccoli", data_types=("Foundation", "SR Legacy", "Foundation"))

    assert route.call_count == 1
    assert body(route.calls.last)["dataType"] == ["Foundation", "SR Legacy"]


async def test_search_cache_expires_after_24h(client, usda, load_fixture, clock):
    route = usda.post("/foods/search").mock(return_value=ok(load_fixture, "search_broccoli.json"))

    await client.search("broccoli")
    clock.advance(SEARCH_TTL_S - 1)
    await client.search("broccoli")
    assert route.call_count == 1

    clock.advance(2)
    await client.search("broccoli")
    assert route.call_count == 2


# --- food cache ----------------------------------------------------------------


async def test_food_cache_hit_and_7_day_expiry(client, usda, load_fixture, clock):
    route = usda.get("/food/2705964").mock(return_value=ok(load_fixture, "food_2705964.json"))

    first = await client.get_food(2705964)
    clock.advance(FOOD_TTL_S - 1)
    assert await client.get_food(2705964) is first
    assert route.call_count == 1

    clock.advance(2)
    await client.get_food(2705964)
    assert route.call_count == 2


async def test_search_never_seeds_food_cache(client, usda, load_fixture):
    usda.post("/foods/search").mock(return_value=ok(load_fixture, "search_white_rice.json"))
    detail = usda.get("/food/2779250").mock(return_value=ok(load_fixture, "food_2779250.json"))

    page = await client.search("white rice")
    from_search = next(r for r in page.results if r.fdc_id == 2779250)
    food = await client.get_food(2779250)

    assert detail.call_count == 1
    assert from_search.per100.kcal == 371.0
    assert food.per100.kcal == 370.83  # the detail value, not the search value


async def test_get_foods_fetches_only_misses_and_keeps_request_order(
    client, usda, load_fixture, batch_responder
):
    usda.get("/food/2705964").mock(return_value=ok(load_fixture, "food_2705964.json"))
    detail_643 = usda.get("/food/2709643")
    batch = usda.post("/foods").mock(side_effect=batch_responder)

    await client.get_food(2705964)  # now cached
    foods = await client.get_foods([2709643, 2705964, 2709643])

    assert [f.fdc_id for f in foods] == [2709643, 2705964, 2709643]
    assert batch.call_count == 1
    assert body(batch.calls.last) == {"fdcIds": [2709643], "format": "full"}

    # The batch filled the food cache.
    assert (await client.get_food(2709643)) is foods[0]
    assert detail_643.call_count == 0


async def test_get_foods_chunks_by_20(client, usda, batch_responder):
    batch = usda.post("/foods").mock(side_effect=batch_responder)
    ids = list(range(1001, 1026))

    foods = await client.get_foods(ids)

    assert [f.fdc_id for f in foods] == ids
    assert [len(body(c)["fdcIds"]) for c in batch.calls] == [20, 5]


async def test_get_foods_missing_ids_raise_not_found(client, usda, batch_responder):
    batch_responder.skip = {1002, 1004}
    usda.post("/foods").mock(side_effect=batch_responder)

    with pytest.raises(UsdaNotFound) as info:
        await client.get_foods([1001, 1002, 1003, 1004])

    assert info.value.fdc_ids == (1002, 1004)


async def test_get_foods_batch_404_raises_not_found(client, usda):
    usda.post("/foods").mock(return_value=httpx.Response(404))

    with pytest.raises(UsdaNotFound) as info:
        await client.get_foods([1001, 1002])

    assert info.value.fdc_ids == (1001, 1002)


async def test_get_foods_empty(client, usda):
    assert await client.get_foods([]) == []
    assert usda.calls.call_count == 0


# --- error mapping -------------------------------------------------------------


async def test_404_raises_not_found(client, usda):
    usda.get("/food/123").mock(return_value=httpx.Response(404))

    with pytest.raises(UsdaNotFound) as info:
        await client.get_food(123)

    assert info.value.fdc_ids == (123,)


@pytest.mark.parametrize("header, expected", [
    ({"Retry-After": "120"}, 120),
    ({}, None),
    ({"Retry-After": "Wed, 21 Oct 2026 07:28:00 GMT"}, None),
])
async def test_429_raises_rate_limited_without_retry(client, usda, sleeps, header, expected):
    route = usda.get("/food/123").mock(return_value=httpx.Response(429, headers=header))

    with pytest.raises(UsdaRateLimited) as info:
        await client.get_food(123)

    assert info.value.retry_after == expected
    assert route.call_count == 1
    assert sleeps == []


async def test_5xx_is_retried_once(client, usda, load_fixture, sleeps):
    route = usda.get("/food/2705964").mock(
        side_effect=[httpx.Response(500), ok(load_fixture, "food_2705964.json")]
    )

    food = await client.get_food(2705964)

    assert food.fdc_id == 2705964
    assert route.call_count == 2
    assert sleeps == [RETRY_DELAY_S]


async def test_5xx_twice_raises_upstream_error(client, usda):
    route = usda.get("/food/123").mock(return_value=httpx.Response(503))

    with pytest.raises(UsdaUpstreamError, match="HTTP 503"):
        await client.get_food(123)

    assert route.call_count == 2


async def test_timeout_is_retried_once(client, usda, load_fixture):
    route = usda.post("/foods/search").mock(
        side_effect=[httpx.ConnectTimeout("slow"), ok(load_fixture, "search_pizza.json")]
    )

    page = await client.search("pizza")

    assert len(page.results) == 5
    assert route.call_count == 2


@pytest.mark.parametrize("error, message", [
    (httpx.ReadTimeout("slow"), "timed out"),
    (httpx.ConnectError("refused"), "connection failed"),
])
async def test_transport_errors_twice_raise_upstream_error(client, usda, error, message):
    route = usda.get("/food/123").mock(side_effect=error)

    with pytest.raises(UsdaUpstreamError, match=message):
        await client.get_food(123)

    assert route.call_count == 2


@pytest.mark.parametrize("status, message", [
    (400, "HTTP 400"),
    (401, "rejected the API key"),
    (403, "rejected the API key"),
])
async def test_4xx_raises_upstream_error_without_retry(client, usda, sleeps, status, message):
    route = usda.get("/food/123").mock(return_value=httpx.Response(status))

    with pytest.raises(UsdaUpstreamError, match=message):
        await client.get_food(123)

    assert route.call_count == 1
    assert sleeps == []


async def test_non_json_200_raises_upstream_error(client, usda):
    usda.get("/food/123").mock(return_value=httpx.Response(200, text="<html>oops</html>"))

    with pytest.raises(UsdaUpstreamError, match="not JSON"):
        await client.get_food(123)


async def test_wrong_shape_200_raises_upstream_error(client, usda):
    usda.post("/foods/search").mock(return_value=httpx.Response(200, json={"unexpected": True}))

    with pytest.raises(UsdaUpstreamError):
        await client.search("rice")


async def test_detail_for_a_different_id_raises_upstream_error(client, usda, load_fixture):
    usda.get("/food/123").mock(return_value=ok(load_fixture, "food_2705964.json"))

    with pytest.raises(UsdaUpstreamError, match="asked for 123"):
        await client.get_food(123)


async def test_errors_are_not_cached(client, usda, load_fixture):
    route = usda.get("/food/2705964").mock(side_effect=[
        httpx.Response(500), httpx.Response(500), ok(load_fixture, "food_2705964.json"),
    ])

    with pytest.raises(UsdaUpstreamError):
        await client.get_food(2705964)
    food = await client.get_food(2705964)

    assert food.fdc_id == 2705964
    assert route.call_count == 3


async def test_unsupported_food_is_not_cached(client, usda, load_fixture):
    branded = load_fixture("food_2709643.json")
    branded["dataType"] = "Branded"
    route = usda.get("/food/2709643").mock(return_value=httpx.Response(200, json=branded))

    for _ in range(2):
        with pytest.raises(UsdaUnsupportedFood):
            await client.get_food(2709643)

    assert route.call_count == 2


# --- the key never leaks -------------------------------------------------------

LEAK_SCENARIOS = {
    "404": [httpx.Response(404)],
    "429": [httpx.Response(429, headers={"Retry-After": "60"})],
    "500 twice": [httpx.Response(500), httpx.Response(500)],
    "timeout twice": [httpx.ReadTimeout("slow"), httpx.ReadTimeout("slow")],
    "connect error twice": [httpx.ConnectError("refused"), httpx.ConnectError("refused")],
    "403": [httpx.Response(403, text=f"API_KEY_INVALID {FAKE_KEY}")],
    "400": [httpx.Response(400)],
    "non-JSON 200": [httpx.Response(200, text="<html></html>")],
    "wrong shape 200": [httpx.Response(200, json=[])],
}


@pytest.mark.parametrize("responses", LEAK_SCENARIOS.values(), ids=LEAK_SCENARIOS.keys())
async def test_key_never_in_errors_or_logs(client, usda, caplog, responses):
    caplog.set_level(logging.DEBUG)  # root: also captures httpx and httpcore
    usda.get("/food/123").mock(side_effect=responses)

    with pytest.raises(UsdaError) as info:
        await client.get_food(123)

    exc = info.value
    assert FAKE_KEY not in str(exc)
    assert FAKE_KEY not in repr(exc)
    assert exc.__cause__ is None
    assert exc.__context__ is None  # no chained httpx exception holding the request
    assert FAKE_KEY not in caplog.text


async def test_key_not_in_logs_on_success(client, usda, load_fixture, caplog):
    caplog.set_level(logging.DEBUG)
    usda.get("/food/2705964").mock(return_value=ok(load_fixture, "food_2705964.json"))

    await client.get_food(2705964)

    assert "GET /food/{fdcId} -> HTTP 200" in caplog.text  # logging was captured
    assert FAKE_KEY not in caplog.text


async def test_repr_hides_key(client):
    assert FAKE_KEY not in repr(client)
    assert "redacted" in repr(client)


# --- input validation (no request is sent) -------------------------------------


@pytest.mark.parametrize("bad_key", ["", "   ", None])
async def test_empty_key_rejected(bad_key):
    with pytest.raises(ValueError, match="key is empty"):
        UsdaClient(bad_key)


@pytest.mark.parametrize("call", [
    lambda c: c.search(""),
    lambda c: c.search("   "),
    lambda c: c.search("x" * (MAX_QUERY_LEN + 1)),
    lambda c: c.search(123),
    lambda c: c.search("rice", page=0),
    lambda c: c.search("rice", page=True),
    lambda c: c.search("rice", page_size=0),
    lambda c: c.search("rice", page_size=51),
    lambda c: c.search("rice", data_types=()),
    lambda c: c.search("rice", data_types=("Branded",)),
    lambda c: c.search("rice", data_types="Foundation"),
    lambda c: c.get_food(0),
    lambda c: c.get_food(-1),
    lambda c: c.get_food(True),
    lambda c: c.get_food("2705964"),
    lambda c: c.get_food(2705964.0),
    lambda c: c.get_foods("123"),
    lambda c: c.get_foods([1, 0]),
    lambda c: c.get_foods(list(range(1, MAX_FOODS_PER_CALL + 2))),
])
async def test_invalid_arguments_send_no_request(client, usda, call):
    with pytest.raises(ValueError):
        await call(client)
    assert usda.calls.call_count == 0


async def test_query_at_max_length_is_allowed(client, usda, load_fixture):
    usda.post("/foods/search").mock(return_value=ok(load_fixture, "search_pizza.json"))
    await client.search("x" * MAX_QUERY_LEN)


async def test_default_data_types_are_the_allowed_ones():
    assert ALLOWED_DATA_TYPES == ("Foundation", "SR Legacy", "Survey (FNDDS)")
