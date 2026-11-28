import json
import re
import struct
import zlib
from dataclasses import dataclass
from urllib.parse import urljoin
import aiohttp
from bs4 import BeautifulSoup

URL_REGEX = re.compile(r"https?://[^\s<>\"']+")


@dataclass
class ParsedProduct:
    title: str | None = None
    image_url: str | None = None
    image_bytes: bytes | None = None
    description: str | None = None
    extracted_url: str | None = None
    success: bool = False


def make_placeholder_png(
    width: int = 640, height: int = 240, rgb: tuple[int, int, int] = (237, 231, 246)
) -> bytes:
    """Генерує легкий PNG-банер для карток без власного фото, щоб карусель працювала без видалення повідомлень."""
    raw_row = b"\x00" + bytes(rgb) * width
    raw_data = raw_row * height

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw_data))
        + chunk(b"IEND", b"")
    )


def extract_url(raw_text: str) -> str | None:
    text = raw_text.strip()
    match = URL_REGEX.search(text)
    if match:
        return match.group(0).rstrip(".,);]")
    if "." in text and " " not in text:
        return "https://" + text
    return None


def _extract_json_ld_image(soup: BeautifulSoup) -> str | None:
    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        if not script.string:
            continue
        try:
            payload = json.loads(script.string)
        except Exception:
            continue

        items = payload if isinstance(payload, list) else [payload]
        for entry in items:
            if not isinstance(entry, dict):
                continue
            image = entry.get("image")
            if isinstance(image, str) and image.strip():
                return image.strip()
            if isinstance(image, list) and image:
                first = image[0]
                if isinstance(first, str):
                    return first.strip()
                if isinstance(first, dict) and first.get("url"):
                    return str(first["url"]).strip()
            if isinstance(image, dict) and image.get("url"):
                return str(image["url"]).strip()
    return None


def parse_opengraph_html(html: str, base_url: str = "") -> ParsedProduct:
    soup = BeautifulSoup(html, "html.parser")

    def get_meta(*props: str) -> str | None:
        for prop in props:
            tag = soup.find("meta", attrs={"property": prop}) or soup.find(
                "meta", attrs={"name": prop}
            )
            if tag and tag.get("content"):
                value = tag["content"].strip()
                if value:
                    return value
        return None

    title = get_meta("og:title", "twitter:title")
    if not title:
        h1 = soup.find("h1")
        if h1 and h1.get_text(strip=True):
            title = h1.get_text(strip=True)
    if not title and soup.title and soup.title.string:
        title = soup.title.string.strip()

    raw_image = (
        get_meta("og:image:secure_url", "og:image", "twitter:image", "twitter:image:src")
        or _extract_json_ld_image(soup)
    )
    if not raw_image:
        link_img = soup.find("link", attrs={"rel": "image_src"})
        if link_img and link_img.get("href"):
            raw_image = link_img["href"].strip()

    if not raw_image:
        img_tag = soup.find("img", attrs={"itemprop": "image"})
        if img_tag:
            raw_image = (img_tag.get("src") or img_tag.get("data-src") or "").strip() or None

    image_url = None
    if raw_image:
        resolved = urljoin(base_url, raw_image) if base_url else raw_image
        if resolved.startswith(("http://", "https://")):
            image_url = resolved

    description = get_meta("og:description", "description")

    return ParsedProduct(
        title=title,
        image_url=image_url,
        description=description,
        extracted_url=base_url or None,
        success=bool(title),
    )


async def fetch_product_info(raw_input: str) -> ParsedProduct:
    target_url = extract_url(raw_input)
    if not target_url:
        return ParsedProduct(success=False)

    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/128.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "uk-UA,uk;q=0.9,en-US;q=0.8,en;q=0.7",
    }

    try:
        timeout = aiohttp.ClientTimeout(total=12)
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(target_url, allow_redirects=True) as response:
                if response.status != 200:
                    return ParsedProduct(extracted_url=target_url, success=False)
                final_url = str(response.url)
                html = await response.text(errors="ignore")
                product = parse_opengraph_html(html, base_url=final_url)
                product.extracted_url = final_url

                if product.image_url:
                    img_headers = {
                        **headers,
                        "Accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
                        "Referer": final_url,
                    }
                    try:
                        async with session.get(
                            product.image_url, headers=img_headers, allow_redirects=True
                        ) as img_resp:
                            if img_resp.status == 200:
                                data = await img_resp.read()
                                if len(data) > 500:
                                    product.image_bytes = data
                    except Exception:
                        pass

                return product
    except Exception:
        return ParsedProduct(extracted_url=target_url, success=False)