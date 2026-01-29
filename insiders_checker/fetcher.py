from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable, Optional
from urllib.parse import urlparse

import feedparser
import requests
from bs4 import BeautifulSoup

from .config import CrawlerConfig, FeedConfig, SelectionConfig
from .db import Database


def normalize_datetime(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    try:
        parsed = feedparser._parse_date(value)
    except Exception:
        parsed = None
    if not parsed:
        return None
    return datetime(*parsed[:6]).isoformat()


def extract_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    text = " ".join(part.get_text(" ", strip=True) for part in soup.find_all("p"))
    return re.sub(r"\s+", " ", text).strip()


def guess_primary_source(text: str) -> Optional[str]:
    if not text:
        return None
    patterns = [
        r"по данным\s+([^\.\n]+)",
        r"по информации\s+([^\.\n]+)",
        r"сообщает\s+([^\.\n]+)",
        r"источник:\s*([^\.\n]+)",
        r"according to\s+([^\.\n]+)",
        r"reports\s+([^\.\n]+)",
    ]
    for pattern in patterns:
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return match.group(1).strip()
    return None


def fetch_article_text(url: str, crawler: CrawlerConfig) -> Optional[str]:
    try:
        response = requests.get(url, headers={"User-Agent": crawler.user_agent}, timeout=15)
    except requests.RequestException:
        return None
    if response.status_code >= 400:
        return None
    return extract_text(response.text)


def iter_feed_entries(feed: FeedConfig) -> Iterable[feedparser.FeedParserDict]:
    parsed = feedparser.parse(feed.url)
    return parsed.entries


def is_allowed_site(url: str, selection: SelectionConfig) -> bool:
    if not selection.allowed_sites:
        return True
    netloc = urlparse(url).netloc.lower()
    return any(netloc == site.lower() or netloc.endswith(f".{site.lower()}") for site in selection.allowed_sites)


def is_within_date_range(published: Optional[str], selection: SelectionConfig) -> bool:
    start_raw = selection.date_range.start
    end_raw = selection.date_range.end
    if not start_raw and not end_raw:
        return True
    if not published:
        return False
    try:
        published_dt = datetime.fromisoformat(published)
    except ValueError:
        return False
    if start_raw:
        start_dt = datetime.fromisoformat(start_raw)
        if published_dt < start_dt:
            return False
    if end_raw:
        end_dt = datetime.fromisoformat(end_raw)
        if published_dt > end_dt:
            return False
    return True


def ingest_feeds(
    database: Database,
    feeds: list[FeedConfig],
    crawler: CrawlerConfig,
    selection: SelectionConfig,
) -> int:
    inserted = 0
    for feed in feeds:
        for entry in iter_feed_entries(feed):
            url = entry.get("link")
            title = entry.get("title")
            if not url or not title:
                continue
            if not is_allowed_site(url, selection):
                continue
            published = normalize_datetime(entry.get("published") or entry.get("updated"))
            if not is_within_date_range(published, selection):
                continue
            summary = entry.get("summary")
            content = fetch_article_text(url, crawler)
            primary_source = guess_primary_source(content or summary or "")
            source_site = urlparse(url).netloc
            database.upsert_article(
                url=url,
                title=title,
                published=published,
                summary=summary,
                content=content,
                primary_source=primary_source,
                source_site=source_site,
            )
            inserted += 1
    return inserted
