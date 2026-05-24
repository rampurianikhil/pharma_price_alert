import sqlite3
import pandas as pd
from pathlib import Path
from datetime import datetime

DB_PATH = Path(__file__).parent.parent / "data" / "prices.db"


def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS price_records (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            source      TEXT    NOT NULL,
            symbol      TEXT    NOT NULL,
            name        TEXT,
            price       REAL,
            unit        TEXT,
            recorded_at TEXT    NOT NULL,
            created_at  TEXT    DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS alert_log (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            alert_type TEXT,
            symbol     TEXT,
            message    TEXT,
            sent_at    TEXT DEFAULT (datetime('now'))
        );
    """)
    conn.commit()
    conn.close()


def save_price(source: str, symbol: str, name: str, price: float,
               unit: str = "USD", recorded_at: str = None):
    if recorded_at is None:
        recorded_at = datetime.utcnow().isoformat()
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO price_records (source, symbol, name, price, unit, recorded_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (source, symbol, name, price, unit, recorded_at),
    )
    conn.commit()
    conn.close()


def get_price_history(source: str, symbol: str, days: int = 90) -> pd.DataFrame:
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query(
        """
        SELECT recorded_at AS ds, price AS y
        FROM price_records
        WHERE source = ? AND symbol = ?
        ORDER BY recorded_at ASC
        LIMIT ?
        """,
        conn,
        params=(source, symbol, days),
    )
    conn.close()
    if not df.empty:
        df["ds"] = pd.to_datetime(df["ds"])
        df = df.drop_duplicates("ds").sort_values("ds")
    return df


def log_alert(alert_type: str, symbol: str, message: str):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO alert_log (alert_type, symbol, message) VALUES (?, ?, ?)",
        (alert_type, symbol, message),
    )
    conn.commit()
    conn.close()
