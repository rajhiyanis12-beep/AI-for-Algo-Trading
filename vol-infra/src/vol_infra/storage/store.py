"""Partitioned CSV/JSON storage adapter with append-only raw semantics.

Layout: <root>/<layer>/dt=<date>/<name>.csv — identical schemas for live
and replay writes, plus a JSON manifest per run for lineage.
"""
from __future__ import annotations
import json
import os
from typing import List

import pandas as pd


class Store:
    def __init__(self, root: str):
        self.root = root
        os.makedirs(root, exist_ok=True)

    def _path(self, layer: str, dt: str, name: str, ext: str = "csv") -> str:
        d = os.path.join(self.root, layer, f"dt={dt}")
        os.makedirs(d, exist_ok=True)
        return os.path.join(d, f"{name}.{ext}")

    def write_table(self, layer: str, dt: str, name: str, rows: List[dict]) -> str:
        path = self._path(layer, dt, name)
        pd.DataFrame(rows).to_csv(path, index=False)
        return path

    def append_raw(self, dt: str, rows: List[dict]) -> str:
        path = self._path("raw_market_events", dt, "events")
        df = pd.DataFrame(rows)
        header = not os.path.exists(path)
        df.to_csv(path, mode="a", header=header, index=False)
        return path

    def write_manifest(self, dt: str, manifest: dict) -> str:
        path = self._path("manifests", dt, f"manifest_{manifest['run_id']}", "json")
        with open(path, "w") as f:
            json.dump(manifest, f, indent=2)
        return path
