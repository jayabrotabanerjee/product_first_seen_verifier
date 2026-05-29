from product_first_seen.marketplaces import identify_product


def test_amazon_asin():
    ident = identify_product("https://www.amazon.com/Some-Product/dp/B08N5WRWNW?tag=abc&utm_source=x")
    assert ident.marketplace == "amazon"
    assert ident.product_id == "B08N5WRWNW"
    assert "utm_source" not in ident.normalized_url


def test_walmart_id():
    ident = identify_product("https://www.walmart.com/ip/Test-Product/123456789")
    assert ident.marketplace == "walmart"
    assert ident.product_id == "123456789"


def test_etsy_id():
    ident = identify_product("https://www.etsy.com/listing/987654321/sample-item")
    assert ident.marketplace == "etsy"
    assert ident.product_id == "987654321"


def test_shopify_handle():
    ident = identify_product("https://brand.example.com/products/sample-product?utm_campaign=x")
    assert ident.marketplace == "shopify_or_brand_site"
    assert ident.product_id == "sample-product"
    assert any(u.endswith("/products/sample-product.js") for u in ident.canonical_urls)
