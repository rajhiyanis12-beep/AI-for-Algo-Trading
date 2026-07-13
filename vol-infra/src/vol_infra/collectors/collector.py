"""Raw collector: normalize, stamp, persist. No analytics in the event path."""
from __future__ import annotations
from dataclasses import asdict
from typing import List

from ..connectivity.adapter import BrokerAdapter, RawEvent
from ..storage.store import Store


class RawCollector:
    def __init__(self, adapter: BrokerAdapter, store: Store, session_date: str):
        self.adapter, self.store, self.session_date = adapter, store, session_date
        self.events: List[RawEvent] = []

    def run(self) -> List[RawEvent]:
        self.adapter.connect()
        if not self.adapter.is_healthy():
            raise RuntimeError("broker session unhealthy")
        buffer = []
        for ev in self.adapter.stream_events():
            self.events.append(ev)
            buffer.append(asdict(ev))
        self.store.append_raw(self.session_date, buffer)
        return self.events

    def session_summary(self) -> dict:
        return {"session_id": self.events[0].session_id if self.events else None,
                "event_count": len(self.events)}
