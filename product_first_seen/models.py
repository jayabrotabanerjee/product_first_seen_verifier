from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Optional


@dataclass
class ProductIdentity:
    original_url: str
    normalized_url: str
    domain: str
    marketplace: str = "generic"
    product_id: Optional[str] = None
    product_id_type: Optional[str] = None
    canonical_urls: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class Evidence:
    source: str
    evidence_type: str
    observed_at: Optional[str]
    url: str
    title: Optional[str] = None
    price: Optional[str] = None
    availability: Optional[str] = None
    sellable_indicator: bool = False
    product_match: Optional[bool] = None
    confidence: str = "medium"
    details: dict[str, Any] = field(default_factory=dict)

    def sort_key(self) -> tuple[int, str]:
        if not self.observed_at:
            return (1, "9999-99-99T99:99:99Z")
        return (0, self.observed_at)


@dataclass
class VerificationResult:
    identity: ProductIdentity
    checked_at: str
    first_seen: Optional[Evidence] = None
    first_sellable: Optional[Evidence] = None
    current_page: Optional[Evidence] = None
    evidence: list[Evidence] = field(default_factory=list)
    confidence_score: int = 0
    confidence_label: str = "unknown"
    limitations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
