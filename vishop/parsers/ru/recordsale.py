import json
import re
from decimal import Decimal

from bs4 import BeautifulSoup

from ..base import BaseParser, ParsedOffer


class RecordsaleParser(BaseParser):
    store_slug = "recordsale"
    country = "RU"
    base_url = "https://recordsale.ru"

    def parse_product(self, html: str, url: str) -> ParsedOffer:
        soup = BeautifulSoup(html, "html.parser")
        product = self._find_product(soup, url)

        offer = product.get("offers") or {}
        if isinstance(offer, list):
            offer = offer[0]

        name = (product.get("name") or "").strip()
        brand = product.get("brand") or {}
        artist = (brand.get("name") or "").strip()
        specs = self._specs(soup)

        return ParsedOffer(
            external_id=str(product.get("sku") or ""),
            artist=artist,
            title=self._title_without_artist(name, artist),
            url=offer.get("url") or url,
            price=Decimal(str(offer["price"])),
            currency=offer.get("priceCurrency", "RUB"),
            in_stock=str(offer.get("availability", "")).endswith("InStock"),
            format=specs.get("Формат", ""),
            condition=specs.get("Состояние", ""),
            label=self._clean_label(specs.get("Лейблы", "")),
            year=self._year(specs.get("Издание", "")),
        )

    def parse_sitemap(self, xml: str) -> list[str]:
        return [url for url in super().parse_sitemap(xml) if "/product/" in url]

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

    def _specs(self, soup: BeautifulSoup) -> dict[str, str]:
        specs = {}
        for row in soup.select("div.spec-row"):
            name = row.find("dt")
            value = row.find("dd")
            if name and value:
                specs[name.get_text(strip=True)] = value.get_text(" ", strip=True)
        return specs

    def _title_without_artist(self, name: str, artist: str) -> str:
        if artist and name.lower().startswith(artist.lower()):
            title = name[len(artist) :].lstrip(" -–—,")
            if title:
                return title
        return name

    def _clean_label(self, label: str) -> str:
        return re.sub(r"\s*\([^)]*\)\s*$", "", label).strip()

    def _year(self, edition: str) -> int | None:
        match = re.search(r"\b(19|20)\d{2}\b", edition)
        return int(match.group()) if match else None
