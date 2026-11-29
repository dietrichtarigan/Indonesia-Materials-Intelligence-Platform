"""SQLite store (local-first MVP).

The schema mirrors the PostgreSQL + PostGIS layout in the blueprint so the move is mechanical: ``deposit.lat/lon``
becomes a ``geometry(Point, 4326)``, JSON text columns become ``jsonb``. Raw API payloads are not kept here; they
live in the raw data lake (``data/raw``) with checksums, and rows point at them.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from imip.config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS source (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, kind TEXT, url TEXT, access TEXT, license TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS deposit (
  id TEXT PRIMARY KEY, name TEXT, province TEXT, lat REAL, lon REAL, location_precision TEXT,
  deposit_type TEXT, commodities TEXT, minerals TEXT, slice TEXT, notes TEXT, source TEXT REFERENCES source(id)
);
CREATE TABLE IF NOT EXISTS resource_estimate (
  id INTEGER PRIMARY KEY, deposit_id TEXT REFERENCES deposit(id), commodity TEXT, category TEXT, basis TEXT,
  quantity REAL, quantity_unit TEXT, grade REAL, grade_unit TEXT, classification TEXT, year INTEGER,
  status TEXT, source TEXT REFERENCES source(id), source_ref TEXT
);
CREATE TABLE IF NOT EXISTS element (
  symbol TEXT PRIMARY KEY, name TEXT, z INTEGER, mass REAL, supply_status TEXT, supply_note TEXT, supply_source TEXT
);
CREATE TABLE IF NOT EXISTS precursor (
  id TEXT PRIMARY KEY, formula TEXT, name TEXT, elements TEXT, grade_required TEXT, domestic_status TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS material (
  id TEXT PRIMARY KEY, formula TEXT, reduced_formula TEXT, name TEXT, family TEXT, dimensionality TEXT,
  slice TEXT, elements TEXT, notes TEXT
);
CREATE TABLE IF NOT EXISTS material_record (
  id INTEGER PRIMARY KEY, material_id TEXT REFERENCES material(id), source TEXT, external_id TEXT, formula TEXT,
  space_group TEXT, space_group_number INTEGER, crystal_system TEXT, nsites INTEGER,
  band_gap_ev REAL, band_gap_method TEXT, formation_energy_ev_atom REAL, e_above_hull_ev_atom REAL,
  magmom_muB REAL, dimensionality TEXT, functional TEXT, evidence_type TEXT, source_url TEXT, retrieved_at TEXT,
  raw TEXT, UNIQUE(source, external_id)
);
CREATE TABLE IF NOT EXISTS application (
  id TEXT PRIMARY KEY, name TEXT, domain TEXT, query TEXT
);
CREATE TABLE IF NOT EXISTS edge (
  id INTEGER PRIMARY KEY, src TEXT, src_type TEXT, rel TEXT, dst TEXT, dst_type TEXT, slice TEXT,
  status TEXT DEFAULT 'candidate', evidence_type TEXT DEFAULT 'hypothesis', works INTEGER, works_id INTEGER,
  note TEXT, UNIQUE(src, rel, dst)
);
CREATE TABLE IF NOT EXISTS chain_stage (
  id INTEGER PRIMARY KEY, slice TEXT, element TEXT, stage TEXT, status TEXT, note TEXT, source TEXT,
  UNIQUE(slice, element, stage)
);
CREATE TABLE IF NOT EXISTS publication (
  openalex_id TEXT PRIMARY KEY, doi TEXT, title TEXT, year INTEGER, cited_by INTEGER, venue TEXT,
  is_oa INTEGER, oa_url TEXT, countries TEXT, institutions TEXT, retrieved_at TEXT
);
CREATE TABLE IF NOT EXISTS evidence (
  id INTEGER PRIMARY KEY, subject_type TEXT, subject_id TEXT, edge_id INTEGER REFERENCES edge(id), claim TEXT,
  evidence_type TEXT, source_db TEXT, source_id TEXT, doi TEXT, source_text TEXT, extraction_method TEXT,
  confidence REAL, verification TEXT DEFAULT 'pending', created_at TEXT, reviewed_at TEXT, review_note TEXT,
  UNIQUE(subject_id, source_db, source_id, claim)
);
CREATE TABLE IF NOT EXISTS literature_signal (
  key TEXT PRIMARY KEY, kind TEXT, label TEXT, query TEXT, count INTEGER, count_id INTEGER, per_year TEXT,
  per_year_id TEXT, top_countries TEXT, retrieved_at TEXT
);
CREATE TABLE IF NOT EXISTS ingest_log (
  id INTEGER PRIMARY KEY, pipeline TEXT, started_at TEXT, finished_at TEXT, n_records INTEGER, status TEXT,
  message TEXT, parser_version TEXT
);
"""

JSON_COLS = {"commodities", "minerals", "elements", "raw", "countries", "institutions", "per_year", "per_year_id",
             "top_countries"}


def connect(path: Path | None = None) -> sqlite3.Connection:
    path = Path(path or settings.db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


@contextmanager
def session(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    con = connect(path)
    try:
        yield con
        con.commit()
    finally:
        con.close()


def init(con: sqlite3.Connection) -> None:
    con.executescript(SCHEMA)


def dumps(v: Any) -> Any:
    return json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v


def row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS & d.keys():
        if isinstance(d[k], str) and d[k][:1] in "[{":
            try:
                d[k] = json.loads(d[k])
            except ValueError:
                pass
    return d


def rows(cur) -> list[dict]:
    return [row(r) for r in cur.fetchall()]


def upsert(con: sqlite3.Connection, table: str, data: dict, conflict: str | None = None) -> None:
    cols = list(data)
    vals = [dumps(data[c]) for c in cols]
    sql = f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})"
    if conflict:
        upd = ",".join(f"{c}=excluded.{c}" for c in cols if c not in conflict.split(","))
        sql += f" ON CONFLICT({conflict}) DO UPDATE SET {upd}" if upd else f" ON CONFLICT({conflict}) DO NOTHING"
    else:
        sql = sql.replace("INSERT", "INSERT OR REPLACE", 1)
    con.execute(sql, vals)
