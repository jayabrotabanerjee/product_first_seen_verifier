from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from .models import ProductIdentity
from .url_utils import domain_from_url, normalize_url


def _first_query(parsed, *keys: str) -> str | None:
    qs = parse_qs(parsed.query)
    for key in keys:
        if key in qs and qs[key]:
            return qs[key][0]
    return None


def _add_unique(items: list[str], value: str | None) -> None:
    if value and value not in items:
        items.append(value)


def identify_product(url: str) -> ProductIdentity:
    normalized = normalize_url(url)
    parsed = urlparse(normalized)
    domain = domain_from_url(normalized)
    path = parsed.path
    host = parsed.netloc.lower()
    identity = ProductIdentity(original_url=url, normalized_url=normalized, domain=domain, canonical_urls=[normalized])

    def set_id(marketplace: str, product_id: str | None, product_id_type: str, canonical: str | None = None):
        identity.marketplace = marketplace
        identity.product_id = product_id
        identity.product_id_type = product_id_type if product_id else None
        _add_unique(identity.canonical_urls, canonical)

    if "amazon." in host or domain.startswith("amazon."):
        asin = None
        patterns = [
            r"/(?:dp|gp/product|product)/([A-Z0-9]{10})(?:[/?]|$)",
            r"/([A-Z0-9]{10})(?:[/?]|$)",
        ]
        for pat in patterns:
            m = re.search(pat, path, re.I)
            if m:
                asin = m.group(1).upper()
                break
        asin = asin or _first_query(parsed, "asin", "ASIN")
        set_id("amazon", asin, "ASIN", f"https://www.amazon.com/dp/{asin}" if asin else None)

    elif "walmart." in host:
        m = re.search(r"/(?:ip|product)/(?:[^/]+/)?(\d{5,})", path, re.I)
        pid = m.group(1) if m else _first_query(parsed, "productId", "itemId")
        set_id("walmart", pid, "Walmart item ID", f"https://www.walmart.com/ip/{pid}" if pid else None)

    elif "temu." in host:
        pid = _first_query(parsed, "goods_id", "product_id", "item_id")
        if not pid:
            m = re.search(r"(?:goods_id|product_id|item_id)[=/](\d+)", normalized, re.I)
            pid = m.group(1) if m else None
        set_id("temu", pid, "Temu goods ID", f"https://www.temu.com/goods.html?goods_id={pid}" if pid else None)

    elif "ebay." in host:
        m = re.search(r"/itm/(?:[^/]+/)?(\d{9,15})(?:[/?]|$)", path, re.I)
        pid = m.group(1) if m else _first_query(parsed, "item", "itemid")
        set_id("ebay", pid, "eBay item ID", f"https://www.ebay.com/itm/{pid}" if pid else None)

    elif "etsy." in host:
        m = re.search(r"/listing/(\d+)", path, re.I)
        pid = m.group(1) if m else None
        set_id("etsy", pid, "Etsy listing ID", f"https://www.etsy.com/listing/{pid}" if pid else None)

    elif "aliexpress." in host:
        m = re.search(r"/item/(\d+)\.html", path, re.I)
        pid = m.group(1) if m else _first_query(parsed, "productId")
        set_id("aliexpress", pid, "AliExpress item ID", f"https://www.aliexpress.com/item/{pid}.html" if pid else None)

    elif "target." in host:
        m = re.search(r"/-/A-(\d+)", path, re.I)
        pid = m.group(1) if m else _first_query(parsed, "preselect", "lnk")
        set_id("target", pid, "Target TCIN", f"https://www.target.com/p/-/A-{pid}" if pid else None)

    elif "bestbuy." in host:
        pid = _first_query(parsed, "skuId")
        if not pid:
            m = re.search(r"/(\d{5,})\.p", path, re.I)
            pid = m.group(1) if m else None
        set_id("bestbuy", pid, "Best Buy SKU", f"https://www.bestbuy.com/site/{pid}.p?skuId={pid}" if pid else None)

    elif "homedepot." in host:
        m = re.search(r"/p/(?:[^/]+/)?([A-Z0-9-]{5,})(?:[/?]|$)", path, re.I)
        pid = m.group(1) if m else _first_query(parsed, "mtc", "irgwc")
        set_id("homedepot", pid, "Home Depot product slug/ID", None)

    elif "lowes." in host:
        m = re.search(r"/pd/(?:[^/]+/)?(\d+)", path, re.I)
        pid = m.group(1) if m else _first_query(parsed, "productId")
        set_id("lowes", pid, "Lowes item ID", None)

    elif "costco." in host:
        m = re.search(r"\.product\.(\d+)\.html", path, re.I)
        pid = m.group(1) if m else None
        set_id("costco", pid, "Costco product ID", None)

    elif "wayfair." in host:
        m = re.search(r"-([A-Z0-9]+)\.html", path, re.I)
        pid = m.group(1) if m else None
        set_id("wayfair", pid, "Wayfair SKU", None)

    elif "shein." in host:
        m = re.search(r"-p-(\d+)", path, re.I)
        pid = m.group(1) if m else _first_query(parsed, "goods_id")
        set_id("shein", pid, "SHEIN product ID", None)

    else:
        # Brand-owned sites and long-tail marketplaces. We cannot know every route pattern,
        # so keep exact and cleaned URL and use live JSON-LD / archives.
        identity.marketplace = "generic_or_brand_site"
        identity.notes.append("No marketplace-specific extractor matched; generic URL/archive analysis will be used.")

    # Shopify route detection works for custom domains too.
    m = re.search(r"/products/([^/?#]+)", path, re.I)
    if m:
        handle = m.group(1)
        identity.notes.append(f"Shopify-style product handle detected: {handle}")
        root = f"{parsed.scheme}://{parsed.netloc}"
        _add_unique(identity.canonical_urls, f"{root}/products/{handle}")
        _add_unique(identity.canonical_urls, f"{root}/products/{handle}.js")
        if identity.marketplace == "generic_or_brand_site":
            identity.marketplace = "shopify_or_brand_site"
            identity.product_id = handle
            identity.product_id_type = "product handle"

    return identity


SUPPORTED_MARKETPLACES = [
    "amazon", "walmart", "temu", "ebay", "etsy", "aliexpress", "target", "bestbuy",
    "homedepot", "lowes", "costco", "wayfair", "shein", "shopify_or_brand_site",
    "generic_or_brand_site"
]
