from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional


@dataclass
class Article:
    id: int
    url: str
    title: str
    published: Optional[str]
    summary: Optional[str]
    content: Optional[str]
    primary_source: Optional[str]
    source_site: Optional[str]


@dataclass
class Claim:
    id: int
    article_id: int
    subject: str
    status: str
    status_article_id: Optional[int]


SCHEMA = """
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    published TEXT,
    summary TEXT,
    content TEXT,
    primary_source TEXT,
    source_site TEXT
);

CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    article_id INTEGER NOT NULL,
    subject TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'unknown',
    status_article_id INTEGER,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    UNIQUE(article_id, subject),
    FOREIGN KEY(article_id) REFERENCES articles(id),
    FOREIGN KEY(status_article_id) REFERENCES articles(id)
);

CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    confirmed_count INTEGER NOT NULL DEFAULT 0,
    denied_count INTEGER NOT NULL DEFAULT 0
);
"""


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self.connection:
            self.connection.executescript(SCHEMA)

    def upsert_article(
        self,
        *,
        url: str,
        title: str,
        published: Optional[str],
        summary: Optional[str],
        content: Optional[str],
        primary_source: Optional[str],
        source_site: Optional[str],
    ) -> int:
        with self.connection:
            self.connection.execute(
                """
                INSERT INTO articles (url, title, published, summary, content, primary_source, source_site)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(url) DO UPDATE SET
                    title=excluded.title,
                    published=excluded.published,
                    summary=excluded.summary,
                    content=excluded.content,
                    primary_source=excluded.primary_source,
                    source_site=excluded.source_site
                """,
                (url, title, published, summary, content, primary_source, source_site),
            )
            row = self.connection.execute("SELECT id FROM articles WHERE url = ?", (url,)).fetchone()
            return int(row["id"])

    def add_claim(self, article_id: int, subject: str) -> int:
        with self.connection:
            cursor = self.connection.execute(
                "INSERT OR IGNORE INTO claims (article_id, subject) VALUES (?, ?)",
                (article_id, subject),
            )
            return int(cursor.lastrowid or 0)

    def list_articles(self) -> Iterable[Article]:
        rows = self.connection.execute("SELECT * FROM articles ORDER BY published DESC NULLS LAST, id DESC")
        for row in rows:
            yield Article(**row)

    def list_claims(self) -> Iterable[Claim]:
        rows = self.connection.execute("SELECT * FROM claims ORDER BY created_at DESC, id DESC")
        for row in rows:
            yield Claim(**row)

    def update_claim_status(self, claim_id: int, status: str, status_article_id: Optional[int]) -> None:
        with self.connection:
            self.connection.execute(
                "UPDATE claims SET status = ?, status_article_id = ? WHERE id = ?",
                (status, status_article_id, claim_id),
            )

    def record_source_outcome(self, source_name: str, status: str) -> None:
        if status not in {"confirmed", "denied"}:
            return
        with self.connection:
            self.connection.execute(
                "INSERT INTO sources (name) VALUES (?) ON CONFLICT(name) DO NOTHING",
                (source_name,),
            )
            column = "confirmed_count" if status == "confirmed" else "denied_count"
            self.connection.execute(
                f"UPDATE sources SET {column} = {column} + 1 WHERE name = ?",
                (source_name,),
            )

    def get_source_stats(self, source_name: str) -> tuple[int, int]:
        row = self.connection.execute(
            "SELECT confirmed_count, denied_count FROM sources WHERE name = ?",
            (source_name,),
        ).fetchone()
        if not row:
            return (0, 0)
        return (int(row["confirmed_count"]), int(row["denied_count"]))

    def find_related_articles(self, subject_terms: list[str], exclude_article_id: int) -> Iterable[Article]:
        if not subject_terms:
            return []
        like_clauses = " OR ".join(["title LIKE ? OR summary LIKE ? OR content LIKE ?" for _ in subject_terms])
        params = []
        for term in subject_terms:
            term_like = f"%{term}%"
            params.extend([term_like, term_like, term_like])
        params.append(exclude_article_id)
        query = (
            f"SELECT * FROM articles WHERE ({like_clauses}) AND id != ? ORDER BY published DESC NULLS LAST"
        )
        rows = self.connection.execute(query, params)
        for row in rows:
            yield Article(**row)

    def close(self) -> None:
        self.connection.close()
