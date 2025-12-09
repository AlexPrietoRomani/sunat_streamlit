import os
import sqlite3
from datetime import datetime

DB_PATH = os.environ.get("DB_PATH", "sunat_queries.sqlite")

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS searches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  termino TEXT, encontrados INT, ts DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS requerimientos (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  partida TEXT, fecha_ini TEXT, fecha_fin TEXT, formato TEXT,
  req_id TEXT, ok INT, message TEXT,
  UNIQUE(partida, fecha_ini, fecha_fin, formato, req_id)
);

CREATE TABLE IF NOT EXISTS groups (
  group_code TEXT PRIMARY KEY,
  created_ts DATETIME DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS group_reqs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_code TEXT,
  req_id TEXT,
  partida TEXT,
  fecha_ini TEXT,
  fecha_fin TEXT,
  formato TEXT
);

CREATE TABLE IF NOT EXISTS downloads (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  group_code TEXT,
  req_id TEXT,
  filename TEXT,
  saved_path TEXT,
  rows INT,
  downloaded_ts DATETIME DEFAULT CURRENT_TIMESTAMP
);
"""

def db_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(SCHEMA)
    conn.commit()
    return conn

def new_group_code(conn: sqlite3.Connection) -> str:
    today = datetime.now().strftime("%Y%m%d")
    cur = conn.execute(
        "SELECT group_code FROM groups WHERE group_code LIKE ? ORDER BY group_code DESC LIMIT 1",
        (today + "%",)
    )
    row = cur.fetchone()
    nxt = f"{(int(row[0][-5:]) + 1):05d}" if row else "00001"
    code = today + nxt
    conn.execute("INSERT INTO groups(group_code) VALUES (?)", (code,))
    conn.commit()
    return code
