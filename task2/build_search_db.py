"""Load crawled CSV into SQLite FTS5 database and run sample query."""

from __future__ import annotations

import argparse
import csv
import sqlite3
from pathlib import Path


SCHEMA_SQL = """
DROP TABLE IF EXISTS documents;
DROP TABLE IF EXISTS documents_fts;

CREATE TABLE documents (
    id INTEGER PRIMARY KEY,
    source_path TEXT NOT NULL,
    file_name TEXT NOT NULL,
    file_ext TEXT,
    size_bytes INTEGER,
    parse_status TEXT,
    content TEXT
);

CREATE VIRTUAL TABLE documents_fts USING fts5(
    source_path,
    file_name,
    file_ext,
    content,
    content='documents',
    content_rowid='id'
);
"""


def rebuild_index(conn: sqlite3.Connection) -> None:
    conn.execute("INSERT INTO documents_fts(documents_fts) VALUES('rebuild');")


def load_csv_to_db(csv_path: Path, db_path: Path) -> int:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.executescript(SCHEMA_SQL)

        with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            rows = [
                (
                    r.get("source_path", ""),
                    r.get("file_name", ""),
                    r.get("file_ext", ""),
                    int(r.get("size_bytes", 0) or 0),
                    r.get("parse_status", ""),
                    r.get("content", ""),
                )
                for r in reader
            ]

        conn.executemany(
            """
            INSERT INTO documents (source_path, file_name, file_ext, size_bytes, parse_status, content)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )

        rebuild_index(conn)
        conn.commit()

    return len(rows)


def export_sample_query(
    db_path: Path, query: str, out_csv: Path, limit: int = 20
) -> int:
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        cur = conn.execute(
            """
            SELECT d.id, d.source_path, d.file_name, d.file_ext,
                   substr(d.content, 1, 200) AS snippet,
                   bm25(documents_fts) AS rank
            FROM documents_fts
            JOIN documents d ON d.id = documents_fts.rowid
            WHERE documents_fts MATCH ?
            ORDER BY rank
            LIMIT ?
            """,
            (query, limit),
        )
        rows = cur.fetchall()

    with out_csv.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            ["id", "source_path", "file_name", "file_ext", "snippet", "rank"]
        )
        writer.writerows(rows)

    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load crawler CSV into SQLite FTS5 DB")
    parser.add_argument(
        "--csv", default="output/crawled_data.csv", help="Crawler CSV path"
    )
    parser.add_argument("--db", default="output/search.db", help="SQLite DB path")
    parser.add_argument(
        "--query", default="банковский OR investment OR кредит", help="Sample FTS query"
    )
    parser.add_argument(
        "--query-out",
        default="output/query_results.csv",
        help="Sample query result CSV",
    )
    args = parser.parse_args()

    csv_path = Path(args.csv).resolve()
    db_path = Path(args.db).resolve()
    qout = Path(args.query_out).resolve()

    loaded = load_csv_to_db(csv_path, db_path)
    found = export_sample_query(db_path, args.query, qout)

    print(f"Rows loaded into DB: {loaded}")
    print(f"DB saved to: {db_path}")
    print(f"Sample query hits: {found}")
    print(f"Query result CSV: {qout}")


if __name__ == "__main__":
    main()
