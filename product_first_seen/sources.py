from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote, urlencode

import requests

from .live_extract import extract_from_html, fetch_html
from .models import Evidence, ProductIdentity

WAYBACK_CDX = "https://web.archive.org/cdx"
COMMONCRAWL_COLLINFO = "https://index.commoncrawl.org/collinfo.json"
KEEPA_EPOCH = datetime(2011, 1, 1, tzinfo=timezone.utc)

AMAZON_DOMAIN_IDS = {
    "amazon.com": 1, "amazon.co.uk": 2, "amazon.de": 3, "amazon.fr": 4,
    "amazon.co.jp": 5, "amazon.ca": 6, "amazon.cn": 7, "amazon.it": 8,
    "amazon.es": 9, "amazon.in": 10, "amazon.com.mx": 11, "amazon.com.br": 12,
    "amazon.com.au": 13, "amazon.ae": 14, "amazon.sg": 15, "amazon.nl": 16,
    "amazon.sa": 17, "amazon.se": 18, "amazon.pl": 19, "amazon.eg": 20,
    "amazon.com.tr": 21, "amazon.com.be": 23,
}


def _iso_from_wayback_ts(ts: str) -> str | None:
    try:
        dt = datetime.strptime(ts, "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        return dt.isoformat().replace("+00:00", "Z")
    except Exception:
        return None


def _keepa_minutes_to_iso(value: Any) -> str | None:
    try:
        minutes = int(value)
        if minutes <= 0:
            return None
        return (KEEPA_EPOCH + timedelta(minutes=minutes)).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except Exception:
        return None


def query_wayback_cdx(url: str, limit: int = 50, timeout: int = 20) -> list[Evidence]:
    params = {
        "url": url,
        "output": "json",
        "fl": "timestamp,original,statuscode,mimetype,digest",
        "filter": ["statuscode:200", "mimetype:text/html"],
        "collapse": "digest",
        "limit": str(limit),
    }
    try:
        resp = requests.get(WAYBACK_CDX, params=params, timeout=timeout)
        resp.raise_for_status()
        rows = resp.json()
    except Exception as exc:
        return [Evidence(source="wayback_cdx", evidence_type="query_error", observed_at=None, url=url, confidence="low", details={"error": str(exc)})]

    if not rows or len(rows) <= 1:
        return []
    headers = rows[0]
    evidence = []
    for row in rows[1:]:
        item = dict(zip(headers, row))
        ts = item.get("timestamp")
        original = item.get("original") or url
        observed = _iso_from_wayback_ts(ts) if ts else None
        archive_url = f"https://web.archive.org/web/{ts}/{original}" if ts and original else url
        evidence.append(Evidence(
            source="wayback_cdx",
            evidence_type="archived_html_capture",
            observed_at=observed,
            url=archive_url,
            sellable_indicator=False,
            product_match=None,
            confidence="medium" if observed else "low",
            details=item,
        ))
    return sorted(evidence, key=lambda e: e.sort_key())


def analyze_wayback_capture(evidence: Evidence, timeout: int = 20) -> Evidence:
    ts = evidence.details.get("timestamp")
    original = evidence.details.get("original")
    if not ts or not original:
        return evidence
    raw_url = f"https://web.archive.org/web/{ts}id_/{original}"
    html, details = fetch_html(raw_url, timeout=timeout)
    if not html:
        evidence.details["archive_fetch"] = details
        return evidence
    parsed = extract_from_html(html, evidence.url, observed_at=evidence.observed_at, source="wayback_cdx")
    parsed.evidence_type = "archived_page_sale_analysis"
    parsed.details.update(evidence.details)
    parsed.details["archive_fetch"] = details
    parsed.confidence = "high" if parsed.sellable_indicator and parsed.title else "medium"
    return parsed


def _get_commoncrawl_indexes(timeout: int = 20) -> list[dict[str, Any]]:
    resp = requests.get(COMMONCRAWL_COLLINFO, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    return sorted(data, key=lambda x: x.get("id", ""), reverse=True)


def query_commoncrawl(url: str, max_indexes: int = 12, per_index_limit: int = 5, timeout: int = 20) -> list[Evidence]:
    try:
        indexes = _get_commoncrawl_indexes(timeout=timeout)[:max_indexes]
    except Exception as exc:
        return [Evidence(source="commoncrawl", evidence_type="query_error", observed_at=None, url=url, confidence="low", details={"error": str(exc)})]

    evidence: list[Evidence] = []
    for index in indexes:
        api = index.get("cdx-api")
        if not api:
            continue
        params = {
            "url": url,
            "output": "json",
            "filter": ["status:200", "mime:text/html"],
            "limit": str(per_index_limit),
        }
        try:
            resp = requests.get(api, params=params, timeout=timeout)
            if resp.status_code == 404 or not resp.text.strip():
                continue
            resp.raise_for_status()
            for line in resp.text.splitlines():
                if not line.strip():
                    continue
                item = json.loads(line)
                observed = _iso_from_wayback_ts(str(item.get("timestamp", "")))
                evidence.append(Evidence(
                    source="commoncrawl",
                    evidence_type="crawl_index_record",
                    observed_at=observed,
                    url=item.get("url") or url,
                    sellable_indicator=False,
                    product_match=None,
                    confidence="medium" if observed else "low",
                    details={"index": index.get("id"), **item},
                ))
        except Exception as exc:
            evidence.append(Evidence(source="commoncrawl", evidence_type="query_error", observed_at=None, url=url, confidence="low", details={"index": index.get("id"), "error": str(exc)}))
    return sorted(evidence, key=lambda e: e.sort_key())


def amazon_keepa_domain_id(domain: str) -> int:
    domain = domain.removeprefix("www.").lower()
    for key, value in AMAZON_DOMAIN_IDS.items():
        if domain == key or domain.endswith("." + key):
            return value
    return 1


def query_keepa(identity: ProductIdentity, keepa_key: str | None, timeout: int = 30) -> list[Evidence]:
    if not keepa_key:
        return []
    if identity.marketplace != "amazon" or not identity.product_id:
        return []
    domain_id = amazon_keepa_domain_id(identity.domain)
    params = {
        "key": keepa_key,
        "domain": str(domain_id),
        "asin": identity.product_id,
        "history": "1",
        "stats": "1",
        "offers": "20",
    }
    try:
        resp = requests.get("https://api.keepa.com/product", params=params, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        return [Evidence(source="keepa", evidence_type="query_error", observed_at=None, url=identity.normalized_url, confidence="low", details={"error": str(exc)})]

    products = data.get("products") or []
    if not products:
        return []
    product = products[0]
    evs: list[Evidence] = []
    for key, label in [("trackingSince", "keepa_tracking_started"), ("listedSince", "amazon_listed_since")]:
        iso = _keepa_minutes_to_iso(product.get(key))
        if iso:
            evs.append(Evidence(
                source="keepa",
                evidence_type=label,
                observed_at=iso,
                url=identity.normalized_url,
                title=product.get("title"),
                sellable_indicator=label == "amazon_listed_since",
                product_match=True,
                confidence="high" if key == "listedSince" else "medium",
                details={"asin": identity.product_id, "domain_id": domain_id, key: product.get(key)},
            ))
    return sorted(evs, key=lambda e: e.sort_key())


def candidate_urls(identity: ProductIdentity) -> list[str]:
    urls: list[str] = []
    for url in identity.canonical_urls:
        if url not in urls:
            urls.append(url)
    return urls
