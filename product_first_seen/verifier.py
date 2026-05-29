from __future__ import annotations

from dataclasses import replace
from typing import Iterable

from .live_extract import fetch_live_evidence, fetch_shopify_json
from .marketplaces import identify_product
from .models import Evidence, VerificationResult, utc_now_iso
from .scoring import choose_first_seen, choose_first_sellable, score_result
from .sources import analyze_wayback_capture, candidate_urls, query_commoncrawl, query_keepa, query_wayback_cdx


def _dedupe(evidence: Iterable[Evidence]) -> list[Evidence]:
    seen: set[tuple[str, str, str, str]] = set()
    out: list[Evidence] = []
    for ev in evidence:
        key = (ev.source, ev.evidence_type, ev.observed_at or "", ev.url)
        if key in seen:
            continue
        seen.add(key)
        out.append(ev)
    return sorted(out, key=lambda e: e.sort_key())


def verify_url(
    url: str,
    keepa_key: str | None = None,
    max_wayback: int = 50,
    max_commoncrawl_indexes: int = 12,
    analyze_archives: int = 3,
    timeout: int = 20,
    include_live: bool = True,
    include_commoncrawl: bool = True,
) -> VerificationResult:
    identity = identify_product(url)
    evidence: list[Evidence] = []

    if include_live:
        current = fetch_live_evidence(identity.normalized_url, timeout=timeout)
        evidence.append(current)
        shopify = fetch_shopify_json(identity.normalized_url, timeout=timeout)
        if shopify:
            evidence.append(shopify)
    else:
        current = None

    evidence.extend(query_keepa(identity, keepa_key=keepa_key, timeout=timeout))

    urls = candidate_urls(identity)
    wayback_records: list[Evidence] = []
    for candidate in urls:
        wayback_records.extend(query_wayback_cdx(candidate, limit=max_wayback, timeout=timeout))
    wayback_records = _dedupe(wayback_records)

    if analyze_archives > 0:
        analyzed_keys: set[tuple[str, str]] = set()
        analyzed_count = 0
        enriched: list[Evidence] = []
        for ev in wayback_records:
            key = (ev.details.get("timestamp", ""), ev.details.get("original", ev.url))
            if analyzed_count < analyze_archives and key not in analyzed_keys and ev.observed_at:
                enriched.append(analyze_wayback_capture(ev, timeout=timeout))
                analyzed_keys.add(key)
                analyzed_count += 1
            else:
                enriched.append(ev)
        wayback_records = enriched
    evidence.extend(wayback_records)

    if include_commoncrawl:
        for candidate in urls[:3]:
            evidence.extend(query_commoncrawl(candidate, max_indexes=max_commoncrawl_indexes, per_index_limit=3, timeout=timeout))

    evidence = _dedupe(evidence)
    result = VerificationResult(
        identity=identity,
        checked_at=utc_now_iso(),
        current_page=current if include_live else None,
        evidence=evidence,
    )
    result.first_seen = choose_first_seen(evidence)
    result.first_sellable = choose_first_sellable(evidence)
    result.limitations = [
        "This tool supports any product URL generically, but no public source can guarantee the true first day a seller made a product available everywhere.",
        "Wayback and Common Crawl are independent crawl/archive evidence; they can miss pages, especially pages blocked by robots, login gates, JavaScript rendering, geofencing, or anti-bot systems.",
        "For Amazon, Keepa evidence is usually stronger than generic web archives, but it requires a paid API key and should still be corroborated with archived page captures when the date is important.",
        "For brand-owned Shopify-style stores, product JSON dates can show publication/metadata dates when exposed, but those dates are not always the first public sale date.",
    ]
    return score_result(result)
