from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List

import yaml


@dataclass
class FeedConfig:
    name: str
    url: str


@dataclass
class StorageConfig:
    database_path: Path


@dataclass
class CrawlerConfig:
    user_agent: str


@dataclass
class DateRangeConfig:
    start: str | None
    end: str | None


@dataclass
class SelectionConfig:
    allowed_sites: List[str]
    date_range: DateRangeConfig


@dataclass
class AnalysisConfig:
    rumor_keywords: List[str]
    confirm_keywords: List[str]
    deny_keywords: List[str]
    min_word_length: int
    max_subject_words: int


@dataclass
class AppConfig:
    feeds: List[FeedConfig]
    storage: StorageConfig
    crawler: CrawlerConfig
    selection: SelectionConfig
    analysis: AnalysisConfig


DEFAULT_CONFIG_PATH = Path("config.yaml")


def load_config(path: Path | None = None) -> AppConfig:
    config_path = path or DEFAULT_CONFIG_PATH
    raw: Dict[str, Any] = yaml.safe_load(config_path.read_text(encoding="utf-8"))

    feeds = [FeedConfig(**item) for item in raw["feeds"]]
    storage = StorageConfig(database_path=Path(raw["storage"]["database_path"]))
    crawler = CrawlerConfig(user_agent=raw["crawler"]["user_agent"])
    date_range_raw = raw.get("selection", {}).get("date_range", {})
    selection = SelectionConfig(
        allowed_sites=raw.get("selection", {}).get("allowed_sites", []),
        date_range=DateRangeConfig(
            start=date_range_raw.get("start"),
            end=date_range_raw.get("end"),
        ),
    )
    analysis = AnalysisConfig(
        rumor_keywords=raw["analysis"]["rumor_keywords"],
        confirm_keywords=raw["analysis"]["confirm_keywords"],
        deny_keywords=raw["analysis"]["deny_keywords"],
        min_word_length=int(raw["analysis"]["min_word_length"]),
        max_subject_words=int(raw["analysis"]["max_subject_words"]),
    )

    return AppConfig(
        feeds=feeds,
        storage=storage,
        crawler=crawler,
        selection=selection,
        analysis=analysis,
    )
