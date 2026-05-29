from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from dateutil import parser as date_parser

from .models import Evidence

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ProductFirstSeenVerifier/0.1; +https://example.local/research)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-US,en;q=0.9",
}

SELLABLE_PATTERNS = [
    r"add\s+to\s+cart", r"add\s+to\s+bag", r"buy\s+now", r"in\s+stock",
    r"available\s+now", r"only\s+\d+\s+left", r"checkout", r"ship(?:s|ping)",
    r"deliver(?:y|ed)?", r"sold\s+by", r"seller", r"quantity", r"out\s+of\s+stock",
]
PRICE_PATTERNS = [
    r"[$€£₹]\s?\d{1,5}(?:[,.]\d{2})?",
    r"\bUSD\s?\d{1,5}(?:[,.]\d{2})?",
    r"\bINR\s?\d{1,7}(?:[,.]\d{2})?",
]


def parse_date_maybe(value: Any) -> str | None:
    if not value:
        return None
    try:
        dt = date_parser.parse(str(value))
        if not dt.tzinfo:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    except Exception:
        return None


def text_has_sellable_indicator(text: str) -> bool:
    if not text:
        return False
    low = text.lower()
    return any(re.search(pat, low, re.I) for pat in SELLABLE_PATTERNS)


def extract_price(text: str | None) -> str | None:
    if not text:
        return None
    for pat in PRICE_PATTERNS:
        m = re.search(pat, text)
        if m:
            return m.group(0)
    return None


def _json_loads_lenient(raw: str) -> Any | None:
    raw = raw.strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


def _iter_jsonld_nodes(obj: Any):
    if isinstance(obj, list):
        for item in obj:
            yield from _iter_jsonld_nodes(item)
    elif isinstance(obj, dict):
        yield obj
        graph = obj.get("@graph")
        if isinstance(graph, list):
            for item in graph:
                yield from _iter_jsonld_nodes(item)


def _node_is_product(node: dict[str, Any]) -> bool:
    typ = node.get("@type") or node.get("type")
    if isinstance(typ, list):
        return any(str(t).lower() == "product" for t in typ)
    return str(typ).lower() == "product"


def _first_value(*values: Any) -> str | None:
    for value in values:
        if value is None:
            continue
        if isinstance(value, list) and value:
            value = value[0]
        if isinstance(value, dict):
            continue
        s = str(value).strip()
        if s:
            return s
    return None


def _extract_offer(product: dict[str, Any]) -> tuple[str | None, str | None, str | None]:
    offers = product.get("offers")
    if isinstance(offers, list):
        offers = offers[0] if offers else None
    if not isinstance(offers, dict):
        return None, None, None
    price = _first_value(offers.get("price"), offers.get("lowPrice"), offers.get("highPrice"))
    currency = _first_value(offers.get("priceCurrency"))
    if price and currency and currency not in price:
        price = f"{currency} {price}"
    availability = _first_value(offers.get("availability"), offers.get("itemCondition"))
    valid_from = parse_date_maybe(offers.get("validFrom") or offers.get("priceValidUntil"))
    return price, availability, valid_from


def extract_from_html(html: str, url: str, observed_at: str | None = None, source: str = "live_page") -> Evidence:
    soup = BeautifulSoup(html, "html.parser")
    page_text = soup.get_text(" ", strip=True)
    title = None
    price = None
    availability = None
    dates: list[str] = []

    for script in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        data = _json_loads_lenient(script.get_text("", strip=True))
        if data is None:
            continue
        for node in _iter_jsonld_nodes(data):
            if isinstance(node, dict) and _node_is_product(node):
                title = title or _first_value(node.get("name"), node.get("headline"))
                p, a, offer_date = _extract_offer(node)
                price = price or p
                availability = availability or a
                for key in ("datePublished", "dateCreated", "dateModified", "releaseDate"):
                    d = parse_date_maybe(node.get(key))
                    if d:
                        dates.append(d)
                if offer_date:
                    dates.append(offer_date)

    if not title:
        og = soup.find("meta", property="og:title") or soup.find("meta", attrs={"name": "og:title"})
        if og and og.get("content"):
            title = og["content"].strip()
    if not title and soup.title:
        title = soup.title.get_text(" ", strip=True)

    if not price:
        meta_price = (
            soup.find("meta", property="product:price:amount") or
            soup.find("meta", attrs={"itemprop": "price"}) or
            soup.find(attrs={"itemprop": "price"})
        )
        if meta_price:
            price = meta_price.get("content") or meta_price.get_text(" ", strip=True)
    if not price:
        price = extract_price(page_text[:50000])

    if not availability:
        meta_avail = soup.find("meta", property="product:availability") or soup.find(attrs={"itemprop": "availability"})
        if meta_avail:
            availability = meta_avail.get("content") or meta_avail.get_text(" ", strip=True)

    sellable = text_has_sellable_indicator(page_text) or bool(price and availability)
    if availability and re.search(r"out\s*of\s*stock|sold\s*out|unavailable", availability, re.I):
        # It was still a product listing, but not necessarily sellable at this timestamp.
        sellable = bool(price and text_has_sellable_indicator(page_text))

    chosen_date = observed_at
    if not chosen_date and dates:
        chosen_date = sorted(dates)[0]

    return Evidence(
        source=source,
        evidence_type="html_product_parse",
        observed_at=chosen_date,
        url=url,
        title=title,
        price=price,
        availability=availability,
        sellable_indicator=sellable,
        product_match=None,
        confidence="medium" if title else "low",
        details={"parsed_dates": sorted(set(dates))[:10], "content_length": len(html)},
    )


def fetch_html(url: str, timeout: int = 20) -> tuple[str | None, dict[str, Any]]:
    try:
        resp = requests.get(url, headers=DEFAULT_HEADERS, timeout=timeout, allow_redirects=True)
        details = {"status_code": resp.status_code, "final_url": resp.url, "content_type": resp.headers.get("content-type")}
        if resp.status_code >= 400:
            details["error"] = f"HTTP {resp.status_code}"
            return None, details
        return resp.text, details
    except Exception as exc:
        return None, {"error": str(exc)}


def fetch_live_evidence(url: str, timeout: int = 20) -> Evidence:
    html, details = fetch_html(url, timeout=timeout)
    if not html:
        return Evidence(
            source="live_page",
            evidence_type="fetch_error",
            observed_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            url=url,
            confidence="low",
            details=details,
        )
    ev = extract_from_html(html, details.get("final_url") or url, source="live_page")
    ev.observed_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    ev.details.update(details)
    return ev


def fetch_shopify_json(url: str, timeout: int = 20) -> Evidence | None:
    parsed = urlparse(url)
    m = re.search(r"/products/([^/?#]+)", parsed.path, re.I)
    if not m:
        return None
    handle = m.group(1).removesuffix(".js").removesuffix(".json")
    candidate = f"{parsed.scheme}://{parsed.netloc}/products/{handle}.js"
    try:
        resp = requests.get(candidate, headers=DEFAULT_HEADERS, timeout=timeout)
        if resp.status_code >= 400 or "json" not in (resp.headers.get("content-type", "") + " json"):
            return None
        data = resp.json()
    except Exception as exc:
        return Evidence(
            source="shopify_ajax_product",
            evidence_type="fetch_error",
            observed_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
            url=candidate,
            confidence="low",
            details={"error": str(exc)},
        )

    title = data.get("title")
    observed = parse_date_maybe(data.get("published_at") or data.get("created_at") or data.get("updated_at"))
    price = None
    variants = data.get("variants") or []
    if variants and isinstance(variants, list):
        v0 = variants[0]
        raw_price = v0.get("price") or v0.get("compare_at_price")
        if raw_price is not None:
            # Shopify Ajax prices are often integer cents.
            try:
                cents = int(raw_price)
                price = f"{cents / 100:.2f}"
            except Exception:
                price = str(raw_price)
    available = data.get("available")
    availability = "available" if available is True else "unavailable" if available is False else None
    return Evidence(
        source="shopify_ajax_product",
        evidence_type="storefront_product_json",
        observed_at=observed,
        url=candidate,
        title=title,
        price=price,
        availability=availability,
        sellable_indicator=available is True or bool(price),
        product_match=True if title else None,
        confidence="medium" if observed else "low",
        details={"id": data.get("id"), "handle": data.get("handle"), "published_at": data.get("published_at"), "created_at": data.get("created_at"), "updated_at": data.get("updated_at")},
    )
