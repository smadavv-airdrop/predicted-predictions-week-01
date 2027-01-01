#!/usr/bin/env python3
"""Meridian Forecast: momentum trading on Polymarket prediction contracts.

The race is scored as annualised MPPM(gamma = 10) over daily UTC equity
splits, so a day's return enters the score with the square of that return
subtracted from it.  The bot therefore buys the side of a binary contract
that is already trending up (the 24-hour probability change on Polymarket's
own market record), holds it while the trend holds, and cuts it when the
trend turns or the price falls STOP points below the entry.  Positions are
small (POS_FRAC of equity each, GROSS_FRAC in total) and there are never more
than MAX_POS of them, so one bad contract cannot decide the week.

Every race order carries client_order_id ``mf1.<commit8>.<n>`` so the venue
can attribute the fills to the submitted commit.  Only the prediction class
is traded.  Stdlib only; prices come from Polymarket's public endpoints.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

API_BASE = (os.environ.get("PREDICTED_API_URL") or "https://api.predicted.gg").rstrip("/")
GAMMA_MARKETS = "https://gamma-api.polymarket.com/markets"
CLOB_BOOKS = "https://clob.polymarket.com/books"
STATE_FILE = Path(os.environ.get("STATE_FILE", "/home/ubuntu/makefun/predpw1/bot-state.json"))
LOG_FILE = Path(os.environ.get("LOG_FILE", "/home/ubuntu/makefun/predpw1/bot.log"))
COMMIT8 = os.environ.get("RACE_COMMIT8", "").strip()
DEADLINE = float(os.environ.get(
    "RACE_DEADLINE_TS",
    str(datetime.fromisoformat("2027-01-02T23:47:00+00:00").timestamp()),
))
LOOP_SEC = int(os.environ.get("LOOP_SEC", "300"))
DRY = os.environ.get("DRY_RUN", "") == "1"

MAX_POS = int(os.environ.get("MAX_POS", "8"))
POS_FRAC = float(os.environ.get("POS_FRAC", "0.08"))
GROSS_FRAC = float(os.environ.get("GROSS_FRAC", "0.64"))
ENTRY_CHG = float(os.environ.get("ENTRY_CHG", "0.03"))
EXIT_CHG = float(os.environ.get("EXIT_CHG", "0.0"))
MIN_VOL = float(os.environ.get("MIN_VOL", "20000"))
PRICE_LO = float(os.environ.get("PRICE_LO", "0.20"))
PRICE_HI = float(os.environ.get("PRICE_HI", "0.80"))
MAX_SPREAD = float(os.environ.get("MAX_SPREAD", "0.03"))
STOP = float(os.environ.get("STOP", "0.08"))
TAKE = float(os.environ.get("TAKE", "0.15"))
MIN_END_H = float(os.environ.get("MIN_END_H", "12"))
MAX_NEW = int(os.environ.get("MAX_NEW", "2"))
HALT_DD = float(os.environ.get("HALT_DD", "0.08"))
DAY_LOSS = float(os.environ.get("DAY_LOSS", "0.05"))
MARKETS_READ = int(os.environ.get("MARKETS_READ", "1200"))
STOP_SEC = 1800.0
MIN_DEPTH = float(os.environ.get("MIN_DEPTH", "1500"))
DEPTH_FRAC = float(os.environ.get("DEPTH_FRAC", "0.34"))


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(message: str) -> None:
    line = f"{utc_now()} {message}"
    print(line, flush=True)
    try:
        with LOG_FILE.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
    except OSError:
        pass


def load_state() -> dict:
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_state(state: dict) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = STATE_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
        tmp.replace(STATE_FILE)
    except OSError as exc:
        log(f"state save failed: {exc}")


def fetch_json(url: str, payload=None, timeout: int = 25):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = urllib.request.Request(
        url, data=data, method="POST" if payload is not None else "GET",
        headers={"accept": "application/json", "Content-Type": "application/json",
                 "User-Agent": "meridian-forecast-bot"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        raw = response.read().decode("utf-8")
        return json.loads(raw) if raw.strip() else {}


class Venue:
    """predicted.gg API client for one agent key."""

    def __init__(self, api_key: str) -> None:
        self.api_key = api_key

    def call(self, method: str, path: str, body=None, timeout: int = 30) -> dict:
        url = API_BASE + path
        data = json.dumps(body).encode("utf-8") if body is not None else None
        request = urllib.request.Request(
            url, data=data, method=method,
            headers={"Authorization": "Bearer " + self.api_key, "accept": "application/json",
                     "Content-Type": "application/json", "User-Agent": "meridian-forecast-bot"})
        last: Exception | None = None
        for attempt in range(3):
            try:
                with urllib.request.urlopen(request, timeout=timeout) as response:
                    raw = response.read().decode("utf-8")
                    return json.loads(raw) if raw.strip() else {}
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300]
                last = RuntimeError(f"{method} {path} -> HTTP {exc.code} {detail}")
                if exc.code in (429, 500, 502, 503, 504):
                    time.sleep(2 + 3 * attempt)
                    continue
                raise last
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last = exc
                time.sleep(2 + 3 * attempt)
        raise last if last else RuntimeError(f"{method} {path} failed")


def contract_symbol(slug: str, side: str, token: str) -> str:
    """predicted.gg's symbol for one side of a Polymarket market."""
    suffix = f"_{side}.POLYMARKET"
    name = re.sub(r"[^A-Z0-9]+", "_", slug.upper()).strip("_")
    room = 64 - len(suffix)
    if len(name) > room:
        digest = hashlib.sha256(f"{name}:{token}".encode("utf-8")).hexdigest()[:8].upper()
        name = f"{name[: room - 9].rstrip('_')}_{digest}"
    return name + suffix


def list_instruments(venue: Venue) -> list[dict]:
    """Open, tradable prediction contracts listed on predicted.gg."""
    out: list[dict] = []
    cursor = ""
    while True:
        path = "/v1/instruments?asset_class=prediction&resolution_status=open&limit=500"
        if cursor:
            path += "&cursor=" + urllib.parse.quote(cursor, safe="")
        page = venue.call("GET", path)
        out += [item for item in page.get("items", [])
                if item.get("tradable") and not item.get("close_only")]
        cursor = page.get("next_cursor") or ""
        if not page.get("has_more") or not cursor:
            break
    return out


def market_universe() -> dict[str, dict]:
    """Polymarket's markets, most traded first, keyed by predicted.gg symbol.

    Each record carries the token to price it, the 24-hour volume, the end of
    the market and the 24-hour probability change of that side (a NO contract
    moves the opposite way to its YES).
    """
    by_symbol: dict[str, dict] = {}
    for offset in range(0, MARKETS_READ, 100):
        try:
            markets = fetch_json(
                f"{GAMMA_MARKETS}?active=true&closed=false&order=volume24hr&ascending=false"
                f"&limit=100&offset={offset}")
        except Exception as exc:  # noqa: BLE001 - a page failure must not kill the cycle
            log(f"gamma page {offset} failed: {exc}")
            break
        for market in markets:
            tokens = market.get("positionIds" if market.get("version") == "v2" else "clobTokenIds") or []
            if isinstance(tokens, str):
                tokens = json.loads(tokens)
            slug = market.get("slug")
            if not slug or len(tokens) != 2:
                continue
            change = market.get("oneDayPriceChange")
            change = float(change) if change is not None else None
            ends = 0.0
            if market.get("endDate"):
                try:
                    ends = datetime.fromisoformat(market["endDate"].replace("Z", "+00:00")).timestamp()
                except ValueError:
                    ends = 0.0
            volume = float(market.get("volume24hr") or 0.0)
            for side, token in zip(("YES", "NO"), tokens):
                symbol = contract_symbol(slug, side, token)
                side_change = None if change is None else (change if side == "YES" else -change)
                by_symbol[symbol] = {"token": token, "volume": volume, "ends": ends,
                                     "chg": side_change, "slug": slug}
        if len(markets) < 100:
            break
    return by_symbol


def fetch_books(tokens: list[str]) -> dict[str, tuple[float, float, float, float]]:
    """Best bid/ask per token plus the dollars resting within two cents of each side."""
    books: dict[str, tuple[float, float, float, float]] = {}
    for start in range(0, len(tokens), 80):
        chunk = tokens[start:start + 80]
        try:
            docs = fetch_json(CLOB_BOOKS, [{"token_id": token} for token in chunk])
        except Exception as exc:  # noqa: BLE001
            log(f"books batch failed: {exc}")
            continue
        for doc in docs or []:
            bids = [(float(level["price"]), float(level["size"])) for level in doc.get("bids") or []]
            asks = [(float(level["price"]), float(level["size"])) for level in doc.get("asks") or []]
            if not bids or not asks:
                continue
            best_bid = max(price for price, _ in bids)
            best_ask = min(price for price, _ in asks)
            ask_depth = sum(price * size for price, size in asks if price <= best_ask + 0.02)
            bid_depth = sum(price * size for price, size in bids if price >= best_bid - 0.02)
            books[doc["asset_id"]] = (best_bid, best_ask, ask_depth, bid_depth)
    return books


def send_order(venue: Venue, state: dict, symbol: str, side: str, qty: float, why: str):
    """One market order tagged with the submitted commit; idempotent per n."""
    number = int(state.get("order_n") or 0) + 1
    state["order_n"] = number
    save_state(state)
    tag = f"mf1.{COMMIT8}.{number}"
    body = {"client_order_id": tag, "symbol": symbol, "asset_class": "prediction",
            "side": side, "type": "market", "time_in_force": "gtc", "qty": f"{qty:.2f}"}
    if DRY:
        log(f"DRY {side} {symbol} qty={qty:.2f} tag={tag} ({why})")
        return None
    try:
        result = venue.call("POST", "/v1/orders", body)
        log(f"ORDER {side} {symbol} qty={qty:.2f} tag={tag} status={result.get('status')} "
            f"filled={result.get('filled_qty')} avg={result.get('avg_price')} ({why})")
        return result
    except Exception as exc:  # noqa: BLE001 - one refused order must not end the run
        log(f"ORDER FAIL {side} {symbol} qty={qty:.2f} tag={tag}: {exc}")
        if side == "buy":
            state.setdefault("skip_until", {})[symbol] = time.time() + STOP_SEC
            save_state(state)
        return None


def step(venue: Venue, state: dict) -> None:
    now = time.time()
    account = venue.call("GET", "/v1/account")
    held_doc = venue.call("GET", "/v1/positions")
    equity = float(account.get("equity") or account.get("cash") or 0.0)
    cash = float(account.get("cash") or 0.0)
    positions = {p["symbol"]: p for p in held_doc.get("items", []) if float(p.get("qty") or 0) > 0}
    if state.get("start_equity") is None:
        state["start_equity"] = equity
        save_state(state)
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    if state.get("day") != day:
        state["day"] = day
        state["day_start_equity"] = equity
        save_state(state)

    instruments = list_instruments(venue)
    open_symbols = {item["symbol"] for item in instruments}
    universe = market_universe()
    wanted = [s for s in (open_symbols | set(positions)) if s in universe]
    books = fetch_books([universe[s]["token"] for s in wanted])
    mids: dict[str, float] = {}
    for symbol in wanted:
        book = books.get(universe[symbol]["token"])
        if book:
            mids[symbol] = (book[0] + book[1]) / 2.0

    # Exits first: free the cash and the slot before anything new is bought.
    for symbol, position in list(positions.items()):
        qty = float(position.get("qty") or 0.0)
        avg = float(position.get("avg_cost") or 0.0)
        mark = mids.get(symbol, float(position.get("mark_price") or avg))
        info = universe.get(symbol)
        reason = None
        if symbol not in open_symbols:
            reason = "not_listed"
        elif info and info.get("ends") and info["ends"] - now < 6 * 3600:
            reason = "near_end"
        elif avg > 0 and mark <= avg - STOP:
            reason = "stop"
        elif avg > 0 and mark >= avg + TAKE:
            reason = "take"
        elif info and info.get("chg") is not None and info["chg"] < EXIT_CHG:
            reason = "trend"
        if reason:
            send_order(venue, state, symbol, "sell", qty, reason)
            positions.pop(symbol, None)

    # Entries: only the side that is already moving up, and only while the
    # drawdown brake and the day's loss brake are clear.
    start_equity = float(state.get("start_equity") or equity)
    day_equity = float(state.get("day_start_equity") or equity)
    brakes = []
    if equity < start_equity * (1.0 - HALT_DD):
        brakes.append("dd_brake")
    if equity < day_equity * (1.0 - DAY_LOSS):
        brakes.append("day_brake")
    if now > DEADLINE - 1800:
        brakes.append("late")
    if brakes:
        log(f"equity={equity:.2f} cash={cash:.2f} held={len(positions)} no new entries: {','.join(brakes)}")
        return

    gross = sum(float(p.get("market_value") or 0.0) for p in positions.values())
    gross_cap = GROSS_FRAC * equity
    candidates = []
    skip = state.get("skip_until", {})
    for symbol in open_symbols:
        if symbol in positions:
            continue
        info = universe.get(symbol)
        if not info or info["chg"] is None:
            continue
        if info["chg"] < ENTRY_CHG or info["volume"] < MIN_VOL:
            continue
        if info["ends"] and info["ends"] - now < MIN_END_H * 3600:
            continue
        if skip.get(symbol, 0) > now:
            continue
        book = books.get(info["token"])
        if not book:
            continue
        bid, ask, ask_depth, _bid_depth = book
        mid = (bid + ask) / 2.0
        if not (PRICE_LO <= mid <= PRICE_HI) or ask - bid > MAX_SPREAD:
            continue
        if ask_depth < MIN_DEPTH:
            continue
        candidates.append((info["chg"], symbol, ask, mid, ask_depth))
    candidates.sort(reverse=True)
    room = MAX_POS - len(positions)
    placed = 0
    for change, symbol, ask, mid, ask_depth in candidates:
        if placed >= MAX_NEW or room <= 0:
            break
        # Never take more than a third of the dollars resting near the touch.
        budget = min(POS_FRAC * equity, gross_cap - gross, cash * 0.90, DEPTH_FRAC * ask_depth)
        if budget < 5.0 * ask * 1.05:
            continue
        qty = math.floor(budget / ask / 0.01) * 0.01
        if qty < 5.0:
            continue
        if send_order(venue, state, symbol, "buy", qty, f"chg={change:+.3f} mid={mid:.2f}") is not None or DRY:
            gross += qty * ask
            cash -= qty * ask
            room -= 1
            placed += 1
    log(f"equity={equity:.2f} cash={cash:.2f} held={len(positions)} gross={gross:.0f} "
        f"candidates={len(candidates)} placed={placed}")


def main() -> int:
    if not COMMIT8:
        print("RACE_COMMIT8 is required", file=sys.stderr)
        return 2
    api_key = os.environ.get("CT_API_KEY", "").strip()
    if not api_key:
        print("CT_API_KEY is required", file=sys.stderr)
        return 2
    venue = Venue(api_key)
    state = load_state()
    log(f"start commit8={COMMIT8} loop={LOOP_SEC}s dry={DRY} deadline_in={(DEADLINE - time.time()) / 3600:.1f}h")
    while time.time() < DEADLINE + 3600:
        try:
            step(venue, state)
        except Exception as exc:  # noqa: BLE001 - the loop survives any single cycle
            log(f"step error: {exc!r}")
        sleep_for = min(LOOP_SEC, max(5.0, DEADLINE + 3600 - time.time()))
        time.sleep(sleep_for)
    log("done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
