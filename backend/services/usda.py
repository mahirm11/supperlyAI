"""USDA FoodData Central (FDC): response parsers and an async client.

The parsers are pure (no I/O). They turn FDC JSON into ``UsdaFood`` records whose
``per100`` field is a ``macro_calculator.Per100g``. ``UsdaClient`` calls FDC,
caches parsed results and maps HTTP failures to the ``Usda*`` exceptions.

FDC returns nutrients in two shapes (see the fixtures in ``tests/fixtures/usda``):

* search (``POST /foods/search``): flat ``{nutrientId, unitName, value}``, with
  upper-case units ("KCAL", "G").
* detail and batch (``GET /food/{id}``, ``POST /foods``): nested
  ``{nutrient: {id, unitName}, amount}``, with lower-case units. Group-header
  rows ("Proximates", "Lipids", ...) have no ``amount``.

Search values are rounded differently from detail values for the same
``fdcId`` (e.g. protein 28.04 vs 28.0), so search results only label
candidates. Totals and saved meals must use detail or batch values, which match.

The API key is sent only in the ``X-Api-Key`` header, never in a URL (httpx logs
URLs at INFO and puts them in exception messages). Exception messages and log
lines never contain a URL or the key.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Awaitable, Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import batched
from numbers import Real
from typing import Any, NamedTuple

import anyio
import httpx
from cachetools import TTLCache

from backend.services.macro_calculator import _NUTRIENTS, Per100g

logger = logging.getLogger(__name__)

ALLOWED_DATA_TYPES = ("Foundation", "SR Legacy", "Survey (FNDDS)")

# FDC nutrient ids.
ENERGY_KCAL = 1008
ENERGY_ATWATER_SPECIFIC = 2048
ENERGY_ATWATER_GENERAL = 2047
ENERGY_KJ = 1062
PROTEIN = 1003
FAT = 1004
FAT_NLEA = 1085
CARBS_BY_DIFFERENCE = 1005
CARBS_BY_SUMMATION = 1050

KJ_PER_KCAL = 4.184

# kcal sources in priority order, each with the energy_source label it gets.
_KCAL_SOURCES = (
    (ENERGY_KCAL, "1008"),
    (ENERGY_ATWATER_SPECIFIC, "2048"),
    (ENERGY_ATWATER_GENERAL, "2047"),
)
# Energy values we compute ourselves. USDA's 2047/2048 count as published values.
ESTIMATED_ENERGY_SOURCES = frozenset({"kJ", "atwater_computed"})


# --- exceptions ----------------------------------------------------------------


class UsdaError(Exception):
    """Base class. Messages are safe to show: no URL, no API key."""


class UsdaNotFound(UsdaError):
    def __init__(self, fdc_ids: Iterable[int]):
        self.fdc_ids = tuple(fdc_ids)
        ids = ", ".join(str(i) for i in self.fdc_ids)
        super().__init__(f"USDA food not found: fdcId {ids}")


class UsdaRateLimited(UsdaError):
    def __init__(self, retry_after: int | None = None):
        self.retry_after = retry_after
        super().__init__("USDA rate limit reached")


class UsdaUpstreamError(UsdaError):
    """USDA failed or returned something we can't use."""


class UsdaUnsupportedFood(UsdaError):
    """The food's data type is outside ALLOWED_DATA_TYPES (e.g. Branded)."""


# --- records -------------------------------------------------------------------


class Nutrient(NamedTuple):
    amount: float
    unit: str  # lower-cased


@dataclass(frozen=True)
class UsdaFood:
    fdc_id: int
    description: str
    data_type: str
    per100: Per100g

    @property
    def missing(self) -> tuple[str, ...]:
        """Nutrient fields USDA has no value for, in ``Macros`` field order."""
        return tuple(n for n in _NUTRIENTS if getattr(self.per100, n) is None)

    @property
    def estimated(self) -> bool:
        """True when kcal was computed by us (from kJ or from macros)."""
        return self.per100.energy_source in ESTIMATED_ENERGY_SOURCES


@dataclass(frozen=True)
class SearchPage:
    page: int
    total_hits: int
    total_pages: int
    # Labels for the picker only; values differ from detail records.
    results: tuple[UsdaFood, ...]


# --- nutrient normalization ----------------------------------------------------


def _number(value: Any) -> float | None:
    """A usable nutrient amount, or None (bool, non-number, NaN/inf, negative)."""
    if isinstance(value, bool) or not isinstance(value, Real):
        return None
    result = float(value)
    if not math.isfinite(result) or result < 0:
        return None
    return result


def _is_id(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _collect(rows: Iterable[tuple[Any, Any, Any]]) -> dict[int, Nutrient]:
    """Map (id, amount, unit) rows to nutrients. The first usable row per id wins."""
    out: dict[int, Nutrient] = {}
    for nutrient_id, amount, unit in rows:
        value = _number(amount)
        if not _is_id(nutrient_id) or value is None or not isinstance(unit, str):
            continue
        out.setdefault(nutrient_id, Nutrient(value, unit.lower()))
    return out


def _detail_rows(entries: Iterable[Any]) -> Iterator[tuple[Any, Any, Any]]:
    for entry in entries:
        if not isinstance(entry, dict) or "amount" not in entry:
            continue  # group-header rows have no amount
        meta = entry.get("nutrient")
        if isinstance(meta, dict):
            yield meta.get("id"), entry["amount"], meta.get("unitName")


def _search_rows(entries: Iterable[Any]) -> Iterator[tuple[Any, Any, Any]]:
    for entry in entries:
        if isinstance(entry, dict):
            yield entry.get("nutrientId"), entry.get("value"), entry.get("unitName")


def _detail_nutrients(entries: Iterable[Any]) -> dict[int, Nutrient]:
    return _collect(_detail_rows(entries))


def _search_nutrients(entries: Iterable[Any]) -> dict[int, Nutrient]:
    return _collect(_search_rows(entries))


# --- macro extraction ----------------------------------------------------------


def _get(nutrients: Mapping[int, Nutrient], nutrient_id: int, unit: str) -> float | None:
    """The amount if present in the expected unit; a wrong unit counts as missing."""
    n = nutrients.get(nutrient_id)
    return n.amount if n is not None and n.unit == unit else None


def _first(nutrients: Mapping[int, Nutrient], unit: str, *ids: int) -> float | None:
    for nutrient_id in ids:
        value = _get(nutrients, nutrient_id, unit)
        if value is not None:
            return value
    return None


def extract_macros(nutrients: Mapping[int, Nutrient]) -> Per100g:
    """Per-100 g macros from normalized nutrients, using the fallback chains.

    kcal: 1008 -> 2048 -> 2047 -> 1062 kJ / 4.184 -> 4P + 4C + 9F -> None
    protein: 1003; carbs: 1005 -> 1050; fat: 1004 -> 1085.
    """
    protein = _get(nutrients, PROTEIN, "g")
    carbs = _first(nutrients, "g", CARBS_BY_DIFFERENCE, CARBS_BY_SUMMATION)
    fat = _first(nutrients, "g", FAT, FAT_NLEA)

    kcal: float | None = None
    source = "none"
    for nutrient_id, label in _KCAL_SOURCES:
        kcal = _get(nutrients, nutrient_id, "kcal")
        if kcal is not None:
            source = label
            break
    else:
        kj = _get(nutrients, ENERGY_KJ, "kj")
        if kj is not None:
            kcal, source = kj / KJ_PER_KCAL, "kJ"
        elif protein is not None and carbs is not None and fat is not None:
            kcal, source = 4 * protein + 4 * carbs + 9 * fat, "atwater_computed"

    return Per100g(
        kcal=kcal,
        protein_g=protein,
        carbs_g=carbs,
        fat_g=fat,
        energy_source=source,
        basis_unit="g",  # Foundation, SR Legacy and FNDDS are all per 100 g
    )


# --- payload parsers -----------------------------------------------------------


def _food_header(food: Any) -> tuple[int, str, str, list] | None:
    """(fdcId, description, dataType, foodNutrients) if well-formed, else None."""
    if not isinstance(food, dict):
        return None
    fdc_id = food.get("fdcId")
    description = food.get("description")
    data_type = food.get("dataType")
    entries = food.get("foodNutrients")
    if (
        not _is_id(fdc_id)
        or fdc_id <= 0
        or not isinstance(description, str)
        or not isinstance(data_type, str)
        or not isinstance(entries, list)
    ):
        return None
    return fdc_id, description, data_type, entries


def parse_food_detail(payload: Any) -> UsdaFood:
    """One food from ``GET /food/{id}`` or one item of ``POST /foods``."""
    header = _food_header(payload)
    if header is None:
        raise UsdaUpstreamError("unexpected food detail shape")
    fdc_id, description, data_type, entries = header
    if data_type not in ALLOWED_DATA_TYPES:
        raise UsdaUnsupportedFood(
            f"fdcId {fdc_id}: data type {data_type!r} is not supported"
        )
    return UsdaFood(fdc_id, description, data_type, extract_macros(_detail_nutrients(entries)))


def parse_foods_batch(payload: Any) -> list[UsdaFood]:
    """The list returned by ``POST /foods``."""
    if not isinstance(payload, list):
        raise UsdaUpstreamError("unexpected foods batch shape")
    return [parse_food_detail(item) for item in payload]


def _parse_search_food(food: Any) -> UsdaFood | None:
    header = _food_header(food)
    if header is None or header[2] not in ALLOWED_DATA_TYPES:
        return None
    fdc_id, description, data_type, entries = header
    return UsdaFood(fdc_id, description, data_type, extract_macros(_search_nutrients(entries)))


def parse_search_response(payload: Any) -> SearchPage:
    """A ``POST /foods/search`` page. Malformed or unsupported foods are skipped;
    the remaining results keep USDA's order."""
    if not isinstance(payload, dict):
        raise UsdaUpstreamError("unexpected search response shape")
    foods = payload.get("foods")
    page = payload.get("currentPage")
    total_hits = payload.get("totalHits")
    total_pages = payload.get("totalPages")
    if not isinstance(foods, list) or not all(
        _is_id(v) and v >= 0 for v in (page, total_hits, total_pages)
    ):
        raise UsdaUpstreamError("unexpected search response shape")
    results = tuple(r for r in map(_parse_search_food, foods) if r is not None)
    return SearchPage(page=page, total_hits=total_hits, total_pages=total_pages, results=results)


# --- client --------------------------------------------------------------------

BASE_URL = "https://api.nal.usda.gov/fdc/v1"
API_KEY_HEADER = "X-Api-Key"
DEFAULT_TIMEOUT_S = 10.0
RETRY_DELAY_S = 0.5
SEARCH_TTL_S = 24 * 3600
SEARCH_CACHE_SIZE = 512
FOOD_TTL_S = 7 * 24 * 3600
FOOD_CACHE_SIZE = 2048
BATCH_LIMIT = 20  # POST /foods accepts at most 20 fdcIds
MAX_FOODS_PER_CALL = 100  # distinct ids per get_foods call
MAX_QUERY_LEN = 200
MAX_PAGE_SIZE = 50


def _clean_query(query: Any) -> str:
    if not isinstance(query, str):
        raise ValueError("query must be a string")
    cleaned = " ".join(query.split())
    if not cleaned:
        raise ValueError("query must not be empty")
    if len(cleaned) > MAX_QUERY_LEN:
        raise ValueError(f"query must be at most {MAX_QUERY_LEN} characters")
    return cleaned


def _check_int(value: Any, name: str, low: int, high: int | None = None) -> int:
    if not _is_id(value) or value < low or (high is not None and value > high):
        bounds = f"between {low} and {high}" if high is not None else f"at least {low}"
        raise ValueError(f"{name} must be an integer {bounds}")
    return value


def _check_fdc_id(value: Any) -> int:
    return _check_int(value, "fdc_id", 1)


def _check_data_types(data_types: Any) -> tuple[str, ...]:
    """A non-empty subset of ALLOWED_DATA_TYPES, in canonical order."""
    if isinstance(data_types, str):
        raise ValueError("data_types must be a sequence of data type names")
    wanted = set(data_types)
    if not wanted or not wanted <= set(ALLOWED_DATA_TYPES):
        raise ValueError(f"data_types must be a non-empty subset of {ALLOWED_DATA_TYPES}")
    return tuple(t for t in ALLOWED_DATA_TYPES if t in wanted)


def _retry_after(response: httpx.Response) -> int | None:
    value = response.headers.get("Retry-After", "").strip()
    return int(value) if value.isdigit() else None


class UsdaClient:
    """Async FDC client with in-process TTL caches.

    Use as ``async with UsdaClient(key) as usda: ...``. Only parsed successes
    are cached; errors never are. The food cache is filled by ``get_food`` and
    ``get_foods`` only, never from search results (their values are rounded
    differently from detail records).
    """

    def __init__(
        self,
        api_key: str,
        *,
        http: httpx.AsyncClient | None = None,
        timeout: float = DEFAULT_TIMEOUT_S,
        retry_delay: float = RETRY_DELAY_S,
        sleep: Callable[[float], Awaitable[Any]] = anyio.sleep,
        timer: Callable[[], float] = time.monotonic,
    ):
        if not isinstance(api_key, str) or not api_key.strip():
            raise ValueError("USDA API key is empty")
        self._key = api_key.strip()
        self._owns_http = http is None
        self._http = http if http is not None else httpx.AsyncClient()
        self._timeout = timeout
        self._retry_delay = retry_delay
        self._sleep = sleep
        self._search_cache: TTLCache = TTLCache(SEARCH_CACHE_SIZE, SEARCH_TTL_S, timer=timer)
        self._food_cache: TTLCache = TTLCache(FOOD_CACHE_SIZE, FOOD_TTL_S, timer=timer)

    def __repr__(self) -> str:
        return f"UsdaClient(base_url={BASE_URL!r}, api_key=<redacted>)"

    async def __aenter__(self) -> UsdaClient:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_http:
            await self._http.aclose()

    # --- public API ------------------------------------------------------------

    async def search(
        self,
        query: str,
        *,
        page: int = 1,
        page_size: int = 5,
        data_types: Sequence[str] = ALLOWED_DATA_TYPES,
    ) -> SearchPage:
        """One page of candidates. Values label the picker only; use get_food for totals."""
        cleaned = _clean_query(query)
        page = _check_int(page, "page", 1)
        page_size = _check_int(page_size, "page_size", 1, MAX_PAGE_SIZE)
        types = _check_data_types(data_types)

        cache_key = (cleaned.casefold(), types, page, page_size)
        cached = self._search_cache.get(cache_key)
        if cached is not None:
            return cached
        body = {"query": cleaned, "dataType": list(types), "pageSize": page_size, "pageNumber": page}
        result = parse_search_response(
            await self._request("POST", "/foods/search", "/foods/search", json=body)
        )
        self._search_cache[cache_key] = result
        return result

    async def get_food(self, fdc_id: int) -> UsdaFood:
        """One food from the details endpoint (cached for 7 days)."""
        fdc_id = _check_fdc_id(fdc_id)
        cached = self._food_cache.get(fdc_id)
        if cached is not None:
            return cached
        payload = await self._request(
            "GET", "/food/{fdcId}", f"/food/{fdc_id}",
            params={"format": "full"}, not_found_ids=(fdc_id,),
        )
        food = parse_food_detail(payload)
        if food.fdc_id != fdc_id:
            raise UsdaUpstreamError(f"GET /food/{{fdcId}}: asked for {fdc_id}, got {food.fdc_id}")
        self._food_cache[fdc_id] = food
        return food

    async def get_foods(self, fdc_ids: Sequence[int]) -> list[UsdaFood]:
        """Foods for ``fdc_ids``, one per requested id, in request order.

        Cache hits are served first; only the misses are fetched, deduplicated,
        in ``POST /foods`` batches of up to 20. Batch values equal detail values.
        Raises ``UsdaNotFound`` listing every id USDA didn't return.
        """
        if isinstance(fdc_ids, (str, bytes)):
            raise ValueError("fdc_ids must be a sequence of integers")
        ids = [_check_fdc_id(i) for i in fdc_ids]
        unique = list(dict.fromkeys(ids))
        if len(unique) > MAX_FOODS_PER_CALL:
            raise ValueError(f"at most {MAX_FOODS_PER_CALL} distinct fdc_ids per call")

        found: dict[int, UsdaFood] = {}
        misses = []
        for fdc_id in unique:
            cached = self._food_cache.get(fdc_id)
            if cached is not None:
                found[fdc_id] = cached
            else:
                misses.append(fdc_id)

        for chunk in batched(misses, BATCH_LIMIT):
            payload = await self._request(
                "POST", "/foods", "/foods",
                json={"fdcIds": list(chunk), "format": "full"}, not_found_ids=chunk,
            )
            wanted = set(chunk)
            for food in parse_foods_batch(payload):
                if food.fdc_id in wanted:
                    found[food.fdc_id] = food
                    self._food_cache[food.fdc_id] = food

        missing = [i for i in misses if i not in found]
        if missing:
            raise UsdaNotFound(missing)
        return [found[i] for i in ids]

    # --- HTTP ------------------------------------------------------------------

    async def _request(
        self,
        method: str,
        template: str,
        path: str,
        *,
        params: dict | None = None,
        json: Any = None,
        not_found_ids: Iterable[int] = (),
    ) -> Any:
        """Send with one retry on 5xx/timeout/transport errors; return parsed JSON.

        Every exception is raised outside an ``except`` block, so it carries no
        chained httpx exception (whose request holds the key header).
        """
        where = f"{method} {template}"
        for attempt in (1, 2):
            retryable = True
            started = time.perf_counter()
            try:
                response = await self._http.request(
                    method,
                    BASE_URL + path,
                    params=params,
                    json=json,
                    headers={API_KEY_HEADER: self._key},
                    timeout=self._timeout,
                )
            except httpx.TimeoutException:
                failure = "timed out"
            except httpx.TransportError:
                failure = "connection failed"
            except httpx.HTTPError:
                failure, retryable = "request failed", False
            else:
                status = response.status_code
                logger.info("USDA %s -> HTTP %d (%.0f ms)", where, status,
                            (time.perf_counter() - started) * 1000)
                if status == 200:
                    return self._json(response, where)
                if status == 404 and not_found_ids:
                    raise UsdaNotFound(not_found_ids)
                if status == 429:
                    raise UsdaRateLimited(_retry_after(response))
                failure = f"HTTP {status}"
                if status in (401, 403):
                    failure += "; USDA rejected the API key"
                retryable = status >= 500

            if not retryable or attempt == 2:
                break
            logger.warning("USDA %s %s; retrying once", where, failure)
            await self._sleep(self._retry_delay)

        raise UsdaUpstreamError(f"{where}: {failure}")

    @staticmethod
    def _json(response: httpx.Response, where: str) -> Any:
        try:
            return response.json()
        except ValueError:
            pass
        raise UsdaUpstreamError(f"{where}: response was not JSON")
