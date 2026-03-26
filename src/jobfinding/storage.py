from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from jobfinding.models import NormalizedOpportunity, RankedOpportunity


SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ranked_opportunities (
    run_id INTEGER NOT NULL,
    opportunity_id TEXT NOT NULL,
    employer_name TEXT NOT NULL,
    title TEXT NOT NULL,
    canonical_url TEXT,
    match_percent INTEGER NOT NULL,
    confidence_percent INTEGER NOT NULL,
    recommendation TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    FOREIGN KEY(run_id) REFERENCES runs(id)
);
"""


def initialize_database(path: str) -> sqlite3.Connection:
    database_path = Path(path)
    database_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(database_path)
    connection.executescript(SCHEMA)
    return connection


def save_ranked_results(path: str, ranked_results: list[RankedOpportunity]) -> int:
    connection = initialize_database(path)
    try:
        cursor = connection.cursor()
        cursor.execute("INSERT INTO runs DEFAULT VALUES")
        run_id = int(cursor.lastrowid)
        for item in ranked_results:
            cursor.execute(
                """
                INSERT INTO ranked_opportunities (
                    run_id,
                    opportunity_id,
                    employer_name,
                    title,
                    canonical_url,
                    match_percent,
                    confidence_percent,
                    recommendation,
                    payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    item.opportunity.opportunity_id,
                    item.opportunity.employer_name,
                    item.opportunity.title,
                    item.opportunity.canonical_url,
                    item.match_percent,
                    item.confidence_percent,
                    item.recommendation,
                    json.dumps(item.to_dict(), indent=2),
                ),
            )
        connection.commit()
        return run_id
    finally:
        connection.close()


def get_latest_run_summary(path: str) -> dict[str, Any] | None:
    database_path = Path(path)
    if not database_path.exists():
        return None
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    try:
        row = connection.execute(
            """
            SELECT runs.id AS run_id, runs.created_at, COUNT(ranked_opportunities.opportunity_id) AS result_count
            FROM runs
            LEFT JOIN ranked_opportunities ON ranked_opportunities.run_id = runs.id
            GROUP BY runs.id, runs.created_at
            ORDER BY runs.id DESC
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None
        return dict(row)
    finally:
        connection.close()


def list_ranked_results(path: str, run_id: int) -> list[RankedOpportunity]:
    database_path = Path(path)
    if not database_path.exists():
        return []
    connection = sqlite3.connect(database_path)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            """
            SELECT payload_json
            FROM ranked_opportunities
            WHERE run_id = ?
            ORDER BY match_percent DESC, confidence_percent DESC, employer_name ASC
            """,
            (run_id,),
        ).fetchall()
        results = []
        for row in rows:
            payload = json.loads(row["payload_json"])
            opportunity = NormalizedOpportunity(**payload["opportunity"])
            results.append(
                RankedOpportunity(
                    opportunity=opportunity,
                    match_percent=int(payload["match_percent"]),
                    confidence_percent=int(payload["confidence_percent"]),
                    subscores=dict(payload["subscores"]),
                    hard_blockers=list(payload["hard_blockers"]),
                    soft_gaps=list(payload["soft_gaps"]),
                    reasons=list(payload["reasons"]),
                    recommendation=str(payload["recommendation"]),
                )
            )
        return results
    finally:
        connection.close()
