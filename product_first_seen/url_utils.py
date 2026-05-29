from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

TRACKING_PREFIXES = ("utm_",)
TRACKING_KEYS = {
    "gclid", "gbraid", "wbraid", "fbclid", "msclkid", "yclid", "mc_cid", "mc_eid",
    "ref", "ref_", "tag", "ascsubtag", "linkCode", "camp", "creative", "sprefix",
    "crid", "keywords", "qid", "sr", "th", "psc", "pd_rd_w", "pd_rd_wg", "pd_rd_r",
    "content-id", "dib", "dib_tag", "currency", "country"
}


def normalize_url(url: str) -> str:
    url = url.strip()
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    parsed = urlparse(url)
    scheme = "https" if parsed.scheme in {"http", "https"} else parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("m."):
        netloc = "www." + netloc[2:]
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/":
        path = path.rstrip("/")
    clean_query = []
    for key, value in parse_qsl(parsed.query, keep_blank_values=True):
        if key.startswith(TRACKING_PREFIXES) or key in TRACKING_KEYS:
            continue
        clean_query.append((key, value))
    query = urlencode(clean_query, doseq=True)
    return urlunparse((scheme, netloc, path, "", query, ""))


def domain_from_url(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def stable_url_key(url: str) -> str:
    parsed = urlparse(normalize_url(url))
    return f"{parsed.netloc}{parsed.path}?{parsed.query}" if parsed.query else f"{parsed.netloc}{parsed.path}"
