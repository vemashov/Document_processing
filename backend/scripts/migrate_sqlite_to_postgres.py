from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import numpy as np

from app.core.database import Database

TABLES = [
    "documents", "conversations", "chunks", "messages", "feedback", "request_logs",
    "retrieval_audits", "retrieval_candidates", "evaluation_datasets", "evaluation_cases",
    "evaluation_runs", "evaluation_results", "app_settings",
]


def migrate(source_path: Path, target_url: str) -> None:
    source = sqlite3.connect(source_path)
    source.row_factory = sqlite3.Row
    target = Database(Path("postgres"), target_url)
    assert target.is_postgres
    for table in TABLES:
        rows = source.execute(f"SELECT * FROM {table}").fetchall()
        if not rows:
            continue
        columns = list(rows[0].keys())
        for row in rows:
            values = [row[column] for column in columns]
            target_columns = list(columns)
            if table == "chunks":
                target_columns.append("embedding_vector")
                vector = np.frombuffer(row["embedding"], dtype=np.float32)
                values.append("[" + ",".join(str(float(item)) for item in vector) + "]")
            placeholders = ["CAST(? AS vector)" if column == "embedding_vector" else "?" for column in target_columns]
            sql = f"INSERT INTO {table}({','.join(target_columns)}) VALUES({','.join(placeholders)}) ON CONFLICT DO NOTHING"
            target.execute(sql, tuple(values))
        print(f"{table}: {len(rows)}")
    print("Migration completed; source SQLite was not modified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("target_url")
    args = parser.parse_args()
    migrate(args.source, args.target_url)
