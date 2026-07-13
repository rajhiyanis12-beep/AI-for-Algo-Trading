"""Broker adapter layer.

The rest of the codebase never touches broker-specific callbacks or enums:
it consumes a normalized internal event stream. Two adapters are provided:

* ``SyntheticAdapter`` — deterministic synthetic market generator used for
  development, tests and the demo run (no IBKR entitlement required).
* ``ReplayAdapter`` — re-emits stored raw events (same code path as live).

A production ``IbkrAdapter`` (ib_insync / TWS API) plugs into the exact same
interface: connect / subscribe / event stream / disconnect.
"""
from __future__ import annotations
import math
import random
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, Iterator, List, Optional

from ..universe.contracts import InstrumentMaster, OptionContract, Underlying
from ..utils.dates import year_fraction


@dataclass(frozen=True)
class RawEvent:
    """Normalized internal market event (append-only raw layer record)."""
    event_id: str
    session_id: str
    instrument_key: str
    field_name: str        # bid / ask / last / volume / open_interest
    field_value: float
    exchange_ts: str
    receipt_ts: str


class BrokerAdapter(ABC):
    @abstractmethod
    def connect(self) -> None: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def is_healthy(self) -> bool: ...

    @abstractmethod
    def discover_universe(self, session_date: date) -> InstrumentMaster: ...

    @abstractmethod
    def stream_events(self) -> Iterator[RawEvent]: ...


def _svi_total_variance(k: float, t: float) -> float:
    """Reference SVI slice used by the synthetic market (a,b,rho,m,sigma scale with T)."""
    a, b, rho, m, s = 0.012 * t, 0.35 * t, -0.35, 0.0, 0.22
    return a + b * (rho * (k - m) + math.sqrt((k - m) ** 2 + s ** 2))


class SyntheticAdapter(BrokerAdapter):
    """Deterministic synthetic option-market generator.

    Quotes are generated from a smooth SVI surface + microstructure noise,
    plus a configurable fraction of deliberately pathological quotes
    (crossed markets, sub-intrinsic prices, stale zeros) so the QC layer
    has something real to reject.
    """

    def __init__(self, symbol: str = "SYN", spot: float = 100.0, rate: float = 0.03,
                 div_yield: float = 0.01, seed: int = 42, session_id: str = "synth-001",
                 bad_quote_ratio: float = 0.05):
        self.symbol, self.spot, self.rate, self.q = symbol, spot, rate, div_yield
        self.rng = random.Random(seed)
        self.session_id = session_id
        self.bad_quote_ratio = bad_quote_ratio
        self._connected = False
        self._master: Optional[InstrumentMaster] = None
        self._session_date: Optional[date] = None

    # -- lifecycle -----------------------------------------------------
    def connect(self) -> None:
        self._connected = True

    def disconnect(self) -> None:
        self._connected = False

    def is_healthy(self) -> bool:
        return self._connected

    # -- universe ------------------------------------------------------
    def discover_universe(self, session_date: date) -> InstrumentMaster:
        self._session_date = session_date
        expiries = [session_date + timedelta(days=d) for d in (30, 60, 91, 182, 365)]
        strikes = [round(self.spot * m, 1) for m in
                   (0.70, 0.80, 0.85, 0.90, 0.95, 0.975, 1.0, 1.025, 1.05, 1.10, 1.15, 1.20, 1.30)]
        options = [OptionContract(self.symbol, e, k, r)
                   for e in expiries for k in strikes for r in ("C", "P")]
        master = InstrumentMaster(
            as_of_date=session_date,
            underlyings=[Underlying(self.symbol)],
            options=options,
        ).dedupe()
        self._master = master
        return master

    # -- market data ---------------------------------------------------
    def _fair_price(self, c: OptionContract) -> float:
        from ..pricing.european import bs_price
        t = year_fraction(self._session_date, c.expiry)
        f = self.spot * math.exp((self.rate - self.q) * t)
        k = math.log(c.strike / f)
        sigma = math.sqrt(_svi_total_variance(k, t) / t)
        return bs_price(self.spot, c.strike, t, self.rate, self.q, sigma, c.right)

    def stream_events(self) -> Iterator[RawEvent]:
        assert self._master is not None, "discover_universe() must run first"
        ts = f"{self._session_date.isoformat()}T15:30:00+00:00"
        eid = 0

        def emit(key: str, name: str, value: float) -> RawEvent:
            nonlocal eid
            eid += 1
            return RawEvent(f"{self.session_id}-{eid:06d}", self.session_id,
                            key, name, value, ts, ts)

        # underlying quotes
        u = self._master.underlyings[0]
        half = self.spot * 0.0002
        yield emit(u.instrument_key, "bid", self.spot - half)
        yield emit(u.instrument_key, "ask", self.spot + half)
        yield emit(u.instrument_key, "last", self.spot)

        # option quotes
        for c in self._master.options:
            fair = self._fair_price(c)
            if self.rng.random() < self.bad_quote_ratio:
                kind = self.rng.choice(["crossed", "sub_intrinsic", "zero"])
                if kind == "crossed":
                    yield emit(c.instrument_key, "bid", fair * 1.10)
                    yield emit(c.instrument_key, "ask", fair * 0.90)
                elif kind == "sub_intrinsic":
                    intrinsic = max(self.spot - c.strike, 0) if c.right == "C" else max(c.strike - self.spot, 0)
                    px = max(intrinsic * 0.5, 0.01)
                    yield emit(c.instrument_key, "bid", px * 0.98)
                    yield emit(c.instrument_key, "ask", px * 1.02)
                else:
                    yield emit(c.instrument_key, "bid", 0.0)
                    yield emit(c.instrument_key, "ask", 0.0)
                yield emit(c.instrument_key, "open_interest", 0)
                continue
            moneyness = abs(math.log(c.strike / self.spot))
            spread_pct = 0.01 + 0.10 * moneyness + self.rng.uniform(0, 0.01)
            noise = 1.0 + self.rng.gauss(0, 0.002)
            mid = max(fair * noise, 0.01)
            half = mid * spread_pct / 2
            yield emit(c.instrument_key, "bid", max(mid - half, 0.0))
            yield emit(c.instrument_key, "ask", mid + half)
            yield emit(c.instrument_key, "last", mid)
            yield emit(c.instrument_key, "open_interest",
                       max(int(2000 * math.exp(-8 * moneyness) + self.rng.randint(0, 50)), 0))


class ReplayAdapter(BrokerAdapter):
    """Re-emits stored raw events. Same downstream code path as live."""

    def __init__(self, events: List[RawEvent], master: InstrumentMaster):
        self._events, self._master = events, master
        self._connected = False

    def connect(self) -> None:
        self._connected = True

    def disconnect(self) -> None:
        self._connected = False

    def is_healthy(self) -> bool:
        return self._connected

    def discover_universe(self, session_date: date) -> InstrumentMaster:
        return self._master

    def stream_events(self) -> Iterator[RawEvent]:
        yield from self._events
