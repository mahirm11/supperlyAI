"""Fetch real USDA FoodData Central responses and save them as test fixtures.

Run it from your own terminal (it needs network access and backend/.env):

    python backend/scripts/fetch_usda_fixtures.py
    python backend/scripts/fetch_usda_fixtures.py --extra-query "kale raw"
    python backend/scripts/fetch_usda_fixtures.py --sr-legacy-query "chicken breast roasted"
    python backend/scripts/fetch_usda_fixtures.py --force   # refetch and overwrite

Existing fixture files are never overwritten without --force; they are reused
from disk instead, so a rerun with --extra-query only fetches what is new.

The API key is read from backend/.env only. It is passed to httpx through
params, and never printed, logged or written to disk: error messages contain
only the method, endpoint path, status code and query/fdcId, and every file
is checked for the key before it is written.
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import httpx
from dotenv import dotenv_values

KEY_VAR = "USDA_API_KEY"

BASE_URL = "https://api.nal.usda.gov/fdc/v1"
DATA_TYPES = ["Foundation", "SR Legacy", "Survey (FNDDS)"]
QUERIES = ["chicken breast", "white rice", "broccoli", "pizza"]
SEARCH_PAGE_SIZE = 5
DETAILS_PER_SEARCH = 2
BATCH_LIMIT = 20  # POST /foods accepts at most 20 fdcIds
PAUSE_S = 0.5
TIMEOUT_S = 15.0
BODY_PREVIEW = 300  # chars of a USDA error body to show
ENERGY_IDS = (1008, 2047, 2048, 1062)

REPO_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = REPO_ROOT / "backend" / ".env"
OUT_DIR = REPO_ROOT / "tests" / "fixtures" / "usda"
MANIFEST_PATH = OUT_DIR / "manifest.json"


class FetchError(Exception):
    """An error whose message is safe to print (contains no key or URL)."""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


def load_key() -> str:
    if not ENV_PATH.is_file():
        raise FetchError("backend/.env not found")
    key = (dotenv_values(ENV_PATH).get(KEY_VAR) or "").strip()
    if not key:
        raise FetchError(f"{KEY_VAR} not set in backend/.env")
    return key


class Fetcher:
    def __init__(self, client: httpx.Client, key: str, force: bool):
        self.client = client
        self.key = key
        self.force = force
        self.manifest = self._load_manifest()
        self.requests_made = 0

    # --- HTTP ---------------------------------------------------------------

    def _request(self, method: str, path: str, label: str, *, params=None, json_body=None):
        if self.requests_made:
            time.sleep(PAUSE_S)
        self.requests_made += 1
        where = f"{method} {path} ({label})"
        try:
            resp = self.client.request(
                method, path, params={**(params or {}), "api_key": self.key}, json=json_body
            )
        except httpx.TimeoutException:
            raise FetchError(f"{where}: timed out") from None
        except httpx.HTTPError as exc:
            # Don't print str(exc): httpx messages can include the full URL.
            raise FetchError(f"{where}: {type(exc).__name__}") from None
        if resp.status_code != 200:
            hint = {
                429: "rate limited; try again later",
                401: f"check {KEY_VAR} in backend/.env",
                403: f"check {KEY_VAR} in backend/.env",
            }.get(resp.status_code)
            message = f"{where}: HTTP {resp.status_code}"
            if hint:
                message += f"; {hint}"
            raise FetchError(f"{message}\n  response body: {self._safe_body(resp)}")
        try:
            return resp.json()
        except ValueError:
            raise FetchError(f"{where}: response was not JSON") from None

    def _safe_body(self, resp: httpx.Response) -> str:
        """The error body, whitespace-collapsed and cut to BODY_PREVIEW chars.

        The full body is checked for the key before cutting, so a key that
        straddles the cut can't leak partially.
        """
        try:
            text = resp.text
        except Exception:
            return "(unreadable)"
        if self.key in text:
            return "(withheld: body contains the API key)"
        text = " ".join(text.split())
        if not text:
            return "(empty)"
        return text if len(text) <= BODY_PREVIEW else text[:BODY_PREVIEW] + "…"

    # --- files --------------------------------------------------------------

    def _load_manifest(self) -> dict:
        if MANIFEST_PATH.is_file():
            return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        return {
            "note": "Raw USDA FoodData Central API responses (public domain, CC0). "
            "api_key removed from all recorded params.",
            "files": {},
        }

    def _write_json(self, path: Path, data) -> None:
        text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        if self.key in text:
            raise FetchError(f"API key found in data for {path.name}; nothing written")
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)

    def fetch_or_load(self, filename: str, method: str, path: str, label: str, *,
                      params=None, json_body=None):
        target = OUT_DIR / filename
        if target.is_file() and not self.force:
            print(f"  on disk  {filename}")
            return json.loads(target.read_text(encoding="utf-8"))
        data = self._request(method, path, label, params=params, json_body=json_body)
        self._write_json(target, data)
        self.manifest["files"][filename] = {
            "method": method,
            "path": path,
            "params": params or {},
            "json": json_body,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        self._write_json(MANIFEST_PATH, self.manifest)
        print(f"  fetched  {filename}")
        return data


def nutrient_ids(food: dict) -> set[int]:
    ids = set()
    for item in food.get("foodNutrients", []):
        nid = (item.get("nutrient") or {}).get("id", item.get("nutrientId"))
        if nid is not None:
            ids.add(int(nid))
    return ids


def run(key: str, force: bool, extra_queries: list[str], sr_legacy_queries: list[str]) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    # (query, data types, file name, include in batch). Only the default
    # queries feed the batch, so foods_batch.json stays stable across reruns.
    searches = (
        [(q, DATA_TYPES, f"search_{slugify(q)}.json", True) for q in QUERIES]
        + [(q, DATA_TYPES, f"search_{slugify(q)}.json", False) for q in extra_queries]
        + [(q, ["SR Legacy"], f"search_{slugify(q)}_sr_legacy.json", False)
           for q in sr_legacy_queries]
    )
    headers = {"User-Agent": "supperlyai-fixture-fetcher"}
    with httpx.Client(base_url=BASE_URL, timeout=TIMEOUT_S, headers=headers) as client:
        f = Fetcher(client, key, force)

        detail_ids: list[int] = []  # every food to fetch details for, in order
        batch_ids: list[int] = []
        for query, data_types, filename, in_batch in searches:
            # POST with a JSON array: no comma-joined, URL-encoded dataType list.
            body = {"query": query, "dataType": data_types, "pageSize": SEARCH_PAGE_SIZE}
            data = f.fetch_or_load(filename, "POST", "/foods/search",
                                   f"query={query!r}", json_body=body)
            foods = data.get("foods", [])
            if not foods:
                print(f"  warning: no results for {query!r} in {data_types}")
            unexpected = sorted({x.get("dataType") for x in foods} - set(data_types), key=str)
            if unexpected:
                print(f"  warning: {query!r} returned data types outside the filter: {unexpected}")
            for x in foods[:DETAILS_PER_SEARCH]:
                fdc_id = int(x["fdcId"])
                if fdc_id not in detail_ids:
                    detail_ids.append(fdc_id)
                if in_batch and fdc_id not in batch_ids:
                    batch_ids.append(fdc_id)

        details = {}
        for fdc_id in detail_ids:
            details[fdc_id] = f.fetch_or_load(f"food_{fdc_id}.json", "GET", f"/food/{fdc_id}",
                                              f"fdcId={fdc_id}", params={"format": "full"})

        if batch_ids:
            body = {"fdcIds": batch_ids[:BATCH_LIMIT], "format": "full"}
            f.fetch_or_load("foods_batch.json", "POST", "/foods",
                            f"{len(body['fdcIds'])} fdcIds", json_body=body)

    print(f"\n{f.requests_made} request(s) made. Fixtures in {OUT_DIR.relative_to(REPO_ROOT)}/\n")
    print_summary(details)


def print_summary(details: dict[int, dict]) -> None:
    print(f"{'fdcId':>8}  {'dataType':<15} " + " ".join(f"{i:>5}" for i in ENERGY_IDS)
          + "  description")
    no_1008 = []
    for fdc_id, food in details.items():
        ids = nutrient_ids(food)
        marks = " ".join(f"{'yes' if i in ids else '-':>5}" for i in ENERGY_IDS)
        data_type = str(food.get("dataType", "?"))
        print(f"{fdc_id:>8}  {data_type:<15} {marks}  {str(food.get('description', ''))[:60]}")
        if data_type == "Foundation" and 1008 not in ids:
            no_1008.append(fdc_id)
    print()
    if no_1008:
        print(f"Foundation foods without Energy 1008: {no_1008}")
    else:
        print("No Foundation food without Energy 1008 yet; rerun with "
              "--extra-query <food> to find one.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--force", action="store_true",
                        help="refetch and overwrite existing fixture files")
    parser.add_argument("--extra-query", action="append", default=[], metavar="QUERY",
                        help="additional search query (repeatable)")
    parser.add_argument("--sr-legacy-query", action="append", default=[], metavar="QUERY",
                        help='search restricted to dataType ["SR Legacy"], saved as '
                             "search_<query>_sr_legacy.json (repeatable)")
    args = parser.parse_args(argv)

    # httpx logs full request URLs (with the key) at INFO; keep it quiet.
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)

    key = ""
    try:
        key = load_key()
        run(key, args.force, args.extra_query, args.sr_legacy_query)
        return 0
    except FetchError as exc:
        message = str(exc)
        if key:
            message = message.replace(key, "***")
        print(f"error: {message}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130
    except Exception as exc:  # never print the message or traceback: either may hold the URL
        print(f"error: unexpected {type(exc).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
