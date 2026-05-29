from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

from .reporting import markdown_report, write_csv, write_json, write_markdown
from .verifier import verify_url


def _safe_name(url: str) -> str:
    s = re.sub(r"^https?://", "", url.strip(), flags=re.I)
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s).strip("_")
    return s[:120] or "product"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="product-first-seen",
        description="Verify first-seen and first-sellable evidence for marketplace or brand-site product URLs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--keepa-key", default=os.getenv("KEEPA_API_KEY"), help="Optional Keepa API key for Amazon ASIN history. Defaults to KEEPA_API_KEY env var.")
    common.add_argument("--max-wayback", type=int, default=50, help="Max Wayback CDX records to request per candidate URL.")
    common.add_argument("--max-commoncrawl-indexes", type=int, default=12, help="How many recent Common Crawl indexes to query.")
    common.add_argument("--analyze-archives", type=int, default=3, help="Fetch and parse the earliest N Wayback captures for sale indicators. Set 0 for index-only mode.")
    common.add_argument("--timeout", type=int, default=20, help="HTTP timeout in seconds.")
    common.add_argument("--no-live", action="store_true", help="Skip live page fetch/parsing.")
    common.add_argument("--no-commoncrawl", action="store_true", help="Skip Common Crawl index queries.")

    verify = sub.add_parser("verify", parents=[common], help="Verify one product URL.")
    verify.add_argument("url", help="Product listing URL.")
    verify.add_argument("--out", help="Markdown report output path. Prints to stdout if omitted.")
    verify.add_argument("--json", dest="json_out", help="JSON output path.")
    verify.add_argument("--csv", dest="csv_out", help="Evidence CSV output path.")

    batch = sub.add_parser("batch", parents=[common], help="Verify product URLs from a text file, one URL per line.")
    batch.add_argument("file", help="Text file containing product URLs, one per line.")
    batch.add_argument("--out-dir", default="product_first_seen_reports", help="Output directory for reports.")

    return parser


def run_verify(args: argparse.Namespace) -> int:
    result = verify_url(
        args.url,
        keepa_key=args.keepa_key,
        max_wayback=args.max_wayback,
        max_commoncrawl_indexes=args.max_commoncrawl_indexes,
        analyze_archives=args.analyze_archives,
        timeout=args.timeout,
        include_live=not args.no_live,
        include_commoncrawl=not args.no_commoncrawl,
    )
    if args.out:
        write_markdown(result, args.out)
        print(f"Wrote Markdown report: {args.out}")
    else:
        print(markdown_report(result))
    if args.json_out:
        write_json(result, args.json_out)
        print(f"Wrote JSON: {args.json_out}")
    if args.csv_out:
        write_csv(result.evidence, args.csv_out)
        print(f"Wrote CSV: {args.csv_out}")
    return 0


def run_batch(args: argparse.Namespace) -> int:
    urls = [line.strip() for line in Path(args.file).read_text(encoding="utf-8").splitlines() if line.strip() and not line.strip().startswith("#")]
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    summary_rows = []
    for i, url in enumerate(urls, start=1):
        print(f"[{i}/{len(urls)}] {url}", file=sys.stderr)
        result = verify_url(
            url,
            keepa_key=args.keepa_key,
            max_wayback=args.max_wayback,
            max_commoncrawl_indexes=args.max_commoncrawl_indexes,
            analyze_archives=args.analyze_archives,
            timeout=args.timeout,
            include_live=not args.no_live,
            include_commoncrawl=not args.no_commoncrawl,
        )
        base = _safe_name(url)
        md_path = out_dir / f"{base}.md"
        json_path = out_dir / f"{base}.json"
        csv_path = out_dir / f"{base}.csv"
        write_markdown(result, md_path)
        write_json(result, json_path)
        write_csv(result.evidence, csv_path)
        summary_rows.append({
            "url": url,
            "marketplace": result.identity.marketplace,
            "product_id": result.identity.product_id or "",
            "first_seen": result.first_seen.observed_at if result.first_seen else "",
            "first_seen_source": result.first_seen.source if result.first_seen else "",
            "first_sellable": result.first_sellable.observed_at if result.first_sellable else "",
            "first_sellable_source": result.first_sellable.source if result.first_sellable else "",
            "confidence_label": result.confidence_label,
            "confidence_score": str(result.confidence_score),
        })
    import csv
    summary_path = out_dir / "summary.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()) if summary_rows else ["url"])
        writer.writeheader()
        writer.writerows(summary_rows)
    print(f"Wrote batch reports to: {out_dir}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "verify":
        return run_verify(args)
    if args.command == "batch":
        return run_batch(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
