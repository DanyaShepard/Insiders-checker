from __future__ import annotations

import argparse
from pathlib import Path

from .analyzer import evaluate_claims, extract_claims, format_report
from .config import load_config
from .db import Database
from .fetcher import ingest_feeds


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Инструмент для поиска инсайдов и слухов в новостях")
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help="Путь к YAML-конфигу (по умолчанию config.yaml)",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("ingest", help="Собрать статьи из RSS-лент")
    subparsers.add_parser("extract", help="Найти инсайды и слухи в собранных статьях")
    subparsers.add_parser("verify", help="Проверить инсайды на подтверждение или опровержение")
    subparsers.add_parser("report", help="Сформировать отчет по найденным слухам")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    config = load_config(args.config)
    database = Database(config.storage.database_path)

    try:
        if args.command == "ingest":
            inserted = ingest_feeds(database, config.feeds, config.crawler, config.selection)
            print(f"Импортировано статей: {inserted}")
        elif args.command == "extract":
            created = extract_claims(database, config.analysis)
            print(f"Найдено потенциальных инсайдов: {created}")
        elif args.command == "verify":
            statuses = evaluate_claims(database, config.analysis)
            print(format_report(statuses))
        elif args.command == "report":
            statuses = evaluate_claims(database, config.analysis)
            print(format_report(statuses))
    finally:
        database.close()


if __name__ == "__main__":
    main()
