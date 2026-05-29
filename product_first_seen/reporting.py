from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Iterable

from .models import Evidence, VerificationResult


def evidence_to_row(ev: Evidence) -> dict[str, str]:
    return {
        "source": ev.source,
        "evidence_type": ev.evidence_type,
        "observed_at": ev.observed_at or "",
        "url": ev.url,
        "title": ev.title or "",
        "price": ev.price or "",
        "availability": ev.availability or "",
        "sellable_indicator": str(ev.sellable_indicator),
        "product_match": "" if ev.product_match is None else str(ev.product_match),
        "confidence": ev.confidence,
        "details": json.dumps(ev.details, ensure_ascii=False, sort_keys=True),
    }


def write_json(result: VerificationResult, path: str | Path) -> None:
    Path(path).write_text(json.dumps(result.to_dict(), indent=2, ensure_ascii=False), encoding="utf-8")


def write_csv(evidence: Iterable[Evidence], path: str | Path) -> None:
    rows = [evidence_to_row(ev) for ev in evidence]
    fieldnames = list(evidence_to_row(Evidence(source="", evidence_type="", observed_at=None, url="")).keys())
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def markdown_report(result: VerificationResult) -> str:
    ident = result.identity
    lines: list[str] = []
    lines.append(f"# Product First-Seen Verification Report")
    lines.append("")
    lines.append(f"Checked at: `{result.checked_at}`")
    lines.append("")
    lines.append("## Input and identity")
    lines.append("")
    lines.append(f"- Original URL: {ident.original_url}")
    lines.append(f"- Normalized URL: {ident.normalized_url}")
    lines.append(f"- Domain: `{ident.domain}`")
    lines.append(f"- Marketplace/site type: `{ident.marketplace}`")
    if ident.product_id:
        lines.append(f"- Product ID: `{ident.product_id}` ({ident.product_id_type})")
    if ident.notes:
        for note in ident.notes:
            lines.append(f"- Note: {note}")
    lines.append("")

    lines.append("## Conclusion")
    lines.append("")
    if result.first_seen:
        lines.append(f"- First seen evidence: **{result.first_seen.observed_at}** from `{result.first_seen.source}` ({result.first_seen.evidence_type}).")
    else:
        lines.append("- First seen evidence: **not found**.")
    if result.first_sellable:
        lines.append(f"- First sellable evidence: **{result.first_sellable.observed_at}** from `{result.first_sellable.source}` ({result.first_sellable.evidence_type}).")
    else:
        lines.append("- First sellable evidence: **not found**. This means the tool found no dated capture/source that clearly showed sale indicators such as price, stock, add-to-cart, or marketplace listing metadata.")
    lines.append(f"- Overall confidence: **{result.confidence_label}** ({result.confidence_score}/100).")
    lines.append("")

    lines.append("## Evidence table")
    lines.append("")
    lines.append("| Date | Source | Type | Sellable? | Title | Price | Availability | URL |")
    lines.append("|---|---|---|---:|---|---:|---|---|")
    for ev in sorted(result.evidence, key=lambda e: e.sort_key())[:100]:
        title = (ev.title or "").replace("|", "\\|")[:120]
        url = ev.url.replace("|", "%7C")
        lines.append(f"| {ev.observed_at or ''} | {ev.source} | {ev.evidence_type} | {str(ev.sellable_indicator)} | {title} | {ev.price or ''} | {ev.availability or ''} | {url} |")
    lines.append("")

    lines.append("## Limitations")
    lines.append("")
    if result.limitations:
        for item in result.limitations:
            lines.append(f"- {item}")
    else:
        lines.append("- Archive/crawl records prove that a URL was captured or indexed, not necessarily that it was the first day the item was ever available for sale.")
        lines.append("- Marketplace pages can change title, images, sellers, variants, and availability over time.")
        lines.append("- Some sites block archives/crawlers, render content only with JavaScript, or change canonical URLs.")
    lines.append("")
    return "\n".join(lines)


def write_markdown(result: VerificationResult, path: str | Path) -> None:
    Path(path).write_text(markdown_report(result), encoding="utf-8")
