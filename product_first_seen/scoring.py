from __future__ import annotations

from .models import Evidence, VerificationResult


def is_dated_product_evidence(ev: Evidence) -> bool:
    if not ev.observed_at:
        return False
    if ev.evidence_type in {"query_error", "fetch_error"}:
        return False
    return True


def choose_first_seen(evidence: list[Evidence]) -> Evidence | None:
    candidates = [ev for ev in evidence if is_dated_product_evidence(ev)]
    if not candidates:
        return None
    return sorted(candidates, key=lambda e: e.sort_key())[0]


def choose_first_sellable(evidence: list[Evidence]) -> Evidence | None:
    candidates = [ev for ev in evidence if is_dated_product_evidence(ev) and ev.sellable_indicator]
    if not candidates:
        return None
    return sorted(candidates, key=lambda e: e.sort_key())[0]


def confidence_points(ev: Evidence) -> int:
    points = 0
    if ev.observed_at:
        points += 20
    if ev.source == "keepa":
        points += 30
    if ev.source == "wayback_cdx":
        points += 25
    if ev.source == "commoncrawl":
        points += 15
    if ev.source in {"shopify_ajax_product", "live_page"}:
        points += 10
    if ev.title:
        points += 10
    if ev.price:
        points += 10
    if ev.availability:
        points += 10
    if ev.sellable_indicator:
        points += 20
    if ev.product_match is True:
        points += 10
    return points


def score_result(result: VerificationResult) -> VerificationResult:
    score = 0
    if result.first_seen:
        score += min(confidence_points(result.first_seen), 60)
    if result.first_sellable:
        score += min(confidence_points(result.first_sellable), 70)
    sources = {ev.source for ev in result.evidence if ev.observed_at and ev.evidence_type not in {"query_error", "fetch_error"}}
    if len(sources) >= 2:
        score += 15
    if len(sources) >= 3:
        score += 10
    score = max(0, min(100, score))
    result.confidence_score = score
    if score >= 80:
        result.confidence_label = "high"
    elif score >= 55:
        result.confidence_label = "medium"
    elif score >= 25:
        result.confidence_label = "low"
    else:
        result.confidence_label = "unknown"
    return result
