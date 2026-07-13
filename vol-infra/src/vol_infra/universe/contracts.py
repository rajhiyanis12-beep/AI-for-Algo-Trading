"""Canonical instrument master: dataclasses, key construction and parsing.

The canonical instrument key is broker-agnostic. The broker contract id is
stored as an external foreign key only.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import date
from typing import List, Optional

KEY_SEP = "|"


@dataclass(frozen=True)
class Underlying:
    symbol: str
    sec_type: str = "STK"
    exchange: str = "SMART"
    currency: str = "USD"
    contract_id_broker: Optional[int] = None

    @property
    def instrument_key(self) -> str:
        return KEY_SEP.join([self.symbol, self.sec_type, self.exchange, self.currency])


@dataclass(frozen=True)
class OptionContract:
    underlying: str
    expiry: date
    strike: float
    right: str                 # "C" or "P"
    multiplier: int = 100
    exchange: str = "SMART"
    currency: str = "USD"
    contract_id_broker: Optional[int] = None

    def __post_init__(self):
        if self.right not in ("C", "P"):
            raise ValueError(f"right must be C or P, got {self.right}")
        if self.strike <= 0:
            raise ValueError("strike must be positive")
        if self.multiplier <= 0:
            raise ValueError("multiplier must be positive")

    @property
    def instrument_key(self) -> str:
        return KEY_SEP.join([
            self.underlying, "OPT", self.exchange,
            self.expiry.isoformat(), f"{self.strike:.4f}",
            self.right, str(self.multiplier), self.currency,
        ])

    @classmethod
    def from_key(cls, key: str) -> "OptionContract":
        p = key.split(KEY_SEP)
        return cls(underlying=p[0], exchange=p[2],
                   expiry=date.fromisoformat(p[3]), strike=float(p[4]),
                   right=p[5], multiplier=int(p[6]), currency=p[7])

    def to_row(self) -> dict:
        d = asdict(self)
        d["expiry"] = self.expiry.isoformat()
        d["instrument_key"] = self.instrument_key
        return d


@dataclass
class InstrumentMaster:
    """Single source of truth for the tradable universe of one session date."""
    as_of_date: date
    underlyings: List[Underlying] = field(default_factory=list)
    options: List[OptionContract] = field(default_factory=list)
    universe_version: str = "u-1.0.0"

    def get_underlying(self, symbol: str) -> Underlying:
        for u in self.underlyings:
            if u.symbol == symbol:
                return u
        raise KeyError(f"Unresolved underlying: {symbol}")

    def get_option_chain(self, symbol: str, expiry: Optional[date] = None) -> List[OptionContract]:
        chain = [o for o in self.options if o.underlying == symbol
                 and (expiry is None or o.expiry == expiry)]
        if not chain:
            raise KeyError(f"No option chain for {symbol} / {expiry}")
        return chain

    def resolve_contract(self, key: str) -> OptionContract:
        for o in self.options:
            if o.instrument_key == key:
                return o
        raise KeyError(f"Unresolved contract key: {key}")

    def dedupe(self) -> "InstrumentMaster":
        """Remove duplicate contracts deterministically (first occurrence kept)."""
        seen, unique = set(), []
        for o in sorted(self.options, key=lambda c: c.instrument_key):
            if o.instrument_key not in seen:
                seen.add(o.instrument_key)
                unique.append(o)
        self.options = unique
        return self
