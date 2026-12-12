"""
Shared paths and helpers. The data comes from the companion project's warehouse, built by `make data`.
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
COMPANION = ROOT / "vendor" / "payg-experimentation-platform"
WAREHOUSE = COMPANION / "data" / "warehouse.duckdb"
REPORTS = ROOT / "reports"

FEE_FIXED, FEE_PCT = 20.0, 0.01  # mobile-money fee per top-up, paid by the company (same as the companion simulator)


RAW = COMPANION / "data" / "raw"


def raw(table: str) -> str:
    """Absolute path to a raw Parquet file. Use this instead of the companion's staging views, which are relative to its folder."""
    return str(RAW / f"{table}.parquet")


def connect() -> duckdb.DuckDBPyConnection:
    if not WAREHOUSE.exists():
        raise FileNotFoundError(f"{WAREHOUSE} not found: run `make data` first")
    return duckdb.connect(str(WAREHOUSE), read_only=True)


def exp02_result() -> dict:
    """The EXP-02 (1-day top-ups) analysis written by the companion project: the starting point of this case study."""
    return json.loads((COMPANION / "reports" / "analysis" / "EXP-02.json").read_text())
