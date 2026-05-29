# Product First-Seen Verifier

A local CLI tool for estimating when a marketplace or brand-site product listing was first publicly visible and when there is first dated evidence that it was sellable.

This is designed for product-history evidence work across:

- Amazon
- Walmart
- Temu
- eBay
- Etsy
- AliExpress
- Target
- Best Buy
- Home Depot
- Lowe's
- Costco
- Wayfair
- SHEIN
- Shopify-style brand stores
- Generic product URLs on brand-owned sites and long-tail marketplaces

It is intentionally not framed as a magic "first sale date" oracle. Most marketplaces do not expose a public, legally definitive first-sale timestamp. The tool separates:

1. **First seen**: earliest dated evidence that the URL or canonical product URL existed in an archive/crawl/API.
2. **First sellable**: earliest dated evidence showing sale indicators such as price, stock, availability, add-to-cart, buy-now, Keepa listing metadata, or exposed product JSON metadata.
3. **Current product metadata**: title, price, availability, product identifiers, and marketplace-specific IDs when available.

## Why this approach

The tool combines several evidence types:

- **Wayback Machine CDX API** for historical captures of exact and canonical product URLs.
- **Common Crawl CDX indexes** for independent crawl records.
- **Keepa API** for Amazon ASIN history, when you provide a Keepa API key.
- **Live page parsing** for JSON-LD Product schema, Open Graph tags, price text, and availability signals.
- **Shopify Ajax Product JSON** for Shopify-style `/products/{handle}.js` endpoints when exposed.

## Install

```bash
cd product_first_seen_verifier
python -m pip install -e .
```

## Verify one URL

```bash
product-first-seen verify "https://www.amazon.com/dp/B08N5WRWNW" \
  --out report.md \
  --json result.json \
  --csv evidence.csv
```

With Keepa for Amazon:

```bash
export KEEPA_API_KEY="your_keepa_key"
product-first-seen verify "https://www.amazon.com/dp/B08N5WRWNW" --out report.md
```

Or pass the key directly:

```bash
product-first-seen verify "https://www.amazon.com/dp/B08N5WRWNW" --keepa-key "your_keepa_key"
```

## Batch mode

Create `urls.txt`:

```text
https://www.amazon.com/dp/B08N5WRWNW
https://www.walmart.com/ip/example-product/123456789
https://example-brand.com/products/sample-product
```

Run:

```bash
product-first-seen batch urls.txt --out-dir reports
```

Batch mode writes:

- one Markdown report per URL
- one JSON result per URL
- one evidence CSV per URL
- `summary.csv`

## Useful options

```bash
--max-wayback 100
```

Requests more Wayback CDX records per candidate URL.

```bash
--analyze-archives 5
```

Fetches and parses the earliest 5 Wayback captures for sale indicators. This is slower but much stronger than index-only evidence.

```bash
--max-commoncrawl-indexes 24
```

Queries more Common Crawl indexes.

```bash
--no-live
```

Skips current live page parsing.

```bash
--no-commoncrawl
```

Skips Common Crawl.

## Output interpretation

High-confidence evidence usually needs at least one of the following:

- Wayback capture that parses as a product page and shows price/availability/add-to-cart.
- Keepa Amazon listing/history evidence, ideally corroborated with an archived page.
- Shopify product JSON with published metadata plus archive/crawl evidence.
- Multiple independent dated records pointing to the same product URL or product ID.

Lower-confidence evidence includes:

- Archive index records without parsed content.
- Current page metadata only.
- Generic crawl records with no product title or sale indicators.

## Known limitations

- Archive and crawl records can miss the true first sale date.
- Some pages are blocked from archives or are heavily JavaScript-rendered.
- Marketplaces may reuse listing IDs, merge variants, or change titles/images/sellers.
- `Date First Available`, `published_at`, or similar fields may be catalog metadata rather than the first public sale date.
- Temu and many closed marketplaces do not expose a public product-history API comparable to Keepa.

For serious evidence work, use this tool to generate leads and reports, then manually inspect the earliest archived captures and preserve screenshots/PDFs of the strongest sources.
