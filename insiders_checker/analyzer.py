from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Optional

from .config import AnalysisConfig
from .db import Article, Claim, Database

STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "that",
    "this",
    "from",
    "they",
    "their",
    "about",
    "what",
    "как",
    "что",
    "это",
    "для",
    "без",
    "как",
    "или",
    "при",
    "его",
    "её",
    "что",
    "это",
    "так",
    "там",
    "здесь",
    "будет",
    "есть",
    "были",
}


@dataclass
class ClaimStatus:
    claim: Claim
    status_article: Optional[Article]
    truthfulness: Optional[float]


def is_rumor_article(text: str, config: AnalysisConfig) -> bool:
    lower = text.lower()
    return any(keyword.lower() in lower for keyword in config.rumor_keywords)


def extract_subject(text: str, config: AnalysisConfig) -> str:
    words = re.findall(r"[\w\-]+", text.lower())
    filtered = [
        word
        for word in words
        if len(word) >= config.min_word_length and word not in STOPWORDS
    ]
    unique = []
    for word in filtered:
        if word not in unique:
            unique.append(word)
    return " ".join(unique[: config.max_subject_words])


def extract_claims(database: Database, config: AnalysisConfig) -> int:
    created = 0
    for article in database.list_articles():
        text = " ".join(filter(None, [article.title, article.summary or "", article.content or ""]))
        if not is_rumor_article(text, config):
            continue
        subject = extract_subject(article.title, config)
        if not subject:
            continue
        claim_id = database.add_claim(article.id, subject)
        if claim_id:
            created += 1
    return created


def evaluate_claims(database: Database, config: AnalysisConfig) -> list[ClaimStatus]:
    results: list[ClaimStatus] = []
    for claim in database.list_claims():
        status_article = None
        if claim.status == "unknown":
            subject_terms = claim.subject.split()
            related_articles = list(database.find_related_articles(subject_terms, claim.article_id))
            status = "unknown"
            for article in related_articles:
                text = " ".join(filter(None, [article.title, article.summary or "", article.content or ""]))
                lower = text.lower()
                if any(word.lower() in lower for word in config.confirm_keywords):
                    status = "confirmed"
                    status_article = article
                    break
                if any(word.lower() in lower for word in config.deny_keywords):
                    status = "denied"
                    status_article = article
                    break
            if status != "unknown":
                database.update_claim_status(claim.id, status, status_article.id if status_article else None)
                primary_source = _get_primary_source(database, claim.article_id)
                if primary_source:
                    database.record_source_outcome(primary_source, status)
            claim.status = status
        truthfulness = None
        primary_source = _get_primary_source(database, claim.article_id)
        if primary_source:
            truthfulness = compute_truthfulness(database, primary_source)
        results.append(ClaimStatus(claim=claim, status_article=status_article, truthfulness=truthfulness))
    return results


def _get_primary_source(database: Database, article_id: int) -> Optional[str]:
    row = database.connection.execute(
        "SELECT primary_source FROM articles WHERE id = ?",
        (article_id,),
    ).fetchone()
    if row:
        return row["primary_source"]
    return None


def compute_truthfulness(database: Database, source_name: str) -> float:
    confirmed, denied = database.get_source_stats(source_name)
    return (confirmed + 1) / (confirmed + denied + 2)


def format_report(statuses: Iterable[ClaimStatus]) -> str:
    lines = []
    for item in statuses:
        truth = f"{item.truthfulness:.2f}" if item.truthfulness is not None else "n/a"
        lines.append(
            f"Claim #{item.claim.id}: {item.claim.subject} | status={item.claim.status} | truthfulness={truth}"
        )
    return "\n".join(lines)
