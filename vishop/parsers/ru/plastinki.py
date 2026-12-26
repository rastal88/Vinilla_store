import json
import re
from decimal import Decimal

from bs4 import BeautifulSoup

from ..base import BaseParser, ParsedOffer


class PlastinkiParser(BaseParser):
    store_slug = "plastinki"
    country = "RU"
    base_url = "https://plastinki.ru"

    def parse_product(self, html: str, url: str) -> ParsedOffer:
        soup = BeautifulSoup(html, "html.parser")
        product = self._find_product(soup, url)

        offer = product.get("offers") or {}
        if isinstance(offer, list):
            offer = offer[0]

        meta = self._product_meta(soup)
        specs = self._specs(soup)

        artist = (
            meta.get("Исполнитель")
            or specs.get("Артист")
            or (product.get("name") or "").strip()
        )
        h1 = soup.find("h1")
        title = meta.get("Альбом") or (h1.get_text(" ", strip=True) if h1 else "")

        return ParsedOffer(
            external_id=str(product.get("sku") or meta.get("Артикул") or ""),
            artist=artist,
            title=self._clean_title(title),
            url=offer.get("url") or url,
            price=Decimal(str(offer["price"])),
            currency=offer.get("priceCurrency", "RUB"),
            in_stock=str(offer.get("availability", "")).endswith("InStock"),
            format=specs.get("Формат", ""),
            condition="",
            label=specs.get("Лейбл") or meta.get("Лейбл", ""),
            year=self._year(specs.get("Дата релиза", "")),
        )

    def parse_sitemap(self, xml: str) -> list[str]:
        return [
            url
            for url in super().parse_sitemap(xml)
            if re.search(r"/catalog/vinil/[^/]+/?$", url)
        ]

    def _find_product(self, soup: BeautifulSoup, url: str) -> dict:
        for script in soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string or "{}")
            except json.JSONDecodeError:
                continue

            for item in data.get("@graph", [data]):
                if item.get("@type") == "Product":
                    return item

        raise ValueError(f"Product JSON-LD not found: {url}")

    def _product_meta(self, soup: BeautifulSoup) -> dict[str, str]:
        meta = {}
        for span in soup.select(".product__meta span"):
            key, separator, value = span.get_text(" ", strip=True).partition(":")
            if separator:
                meta[key.strip()] = value.strip()
        return meta

    def _specs(self, soup: BeautifulSoup) -> dict[str, str]:
        specs = {}
        for row in soup.select("table.specs tr"):
            name = row.find("th")
            value = row.find("td")
            if name and value:
                specs[name.get_text(strip=True)] = value.get_text(" ", strip=True)
        return specs

    def _clean_title(self, title: str) -> str:
        cleaned = re.sub(
            r'\s*\((?:LP|2LP|\d+LP|7"|10"|12")\)\s*$',
            "",
            title,
            flags=re.IGNORECASE,
        )
        return cleaned.strip()

    def _year(self, date: str) -> int | None:
        match = re.search(r"\b(19|20)\d{2}\b", date)
        return int(match.group()) if match else None
