from services.parser import (
    extract_url,
    parse_opengraph_html,
    make_placeholder_png,
)


def test_extract_url_from_share_text() -> None:
    raw = "Класна книга у книгарні https://ksd.ua/product/book-123?utm_source=app, рекомендую!"
    assert extract_url(raw) == "https://ksd.ua/product/book-123?utm_source=app"


def test_extract_url_adds_https_scheme() -> None:
    assert extract_url("rozetka.com.ua/ua/item/123/") == "https://rozetka.com.ua/ua/item/123/"


def test_extract_url_invalid_text() -> None:
    assert extract_url("просто текст без посилання") is None


def test_parse_opengraph_standard_tags() -> None:
    html = """
    <html>
      <head>
        <meta property="og:title" content="Навушники Sony WH-1000XM5 Black" />
        <meta property="og:image" content="/images/sony-xm5.jpg" />
        <meta property="og:description" content="Бездротові навушники з шумозаглушенням" />
      </head>
      <body><h1>Sony WH-1000XM5</h1></body>
    </html>
    """
    result = parse_opengraph_html(html, base_url="https://shop.example.ua/catalog/audio")
    assert result.success is True
    assert result.title == "Навушники Sony WH-1000XM5 Black"
    assert result.image_url == "https://shop.example.ua/images/sony-xm5.jpg"
    assert result.description == "Бездротові навушники з шумозаглушенням"


def test_parse_opengraph_json_ld_fallback() -> None:
    html = """
    <html>
      <head>
        <title>Книга «Тіні забутих предків»</title>
        <script type="application/ld+json">
          {"@type": "Product", "name": "Тіні забутих предків", "image": ["https://cdn.site.ua/cover.webp"]}
        </script>
      </head>
      <body></body>
    </html>
    """
    result = parse_opengraph_html(html, base_url="https://site.ua/book")
    assert result.success is True
    assert result.title == "Книга «Тіні забутих предків»"
    assert result.image_url == "https://cdn.site.ua/cover.webp"


def test_parse_opengraph_empty_page() -> None:
    result = parse_opengraph_html("<html><body>Access Denied</body></html>")
    assert result.success is False
    assert result.title is None
    assert result.image_url is None


def test_make_placeholder_png_signature() -> None:
    png_data = make_placeholder_png()
    assert png_data.startswith(b"\x89PNG\r\n\x1a\n")
    assert len(png_data) > 100