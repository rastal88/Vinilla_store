from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal
from xml.etree import ElementTree


@dataclass(frozen=True)
class ParsedOffer:
    external_id: str
    artist: str
    title: str
    url: str
    price: Decimal
    currency: str
    in_stock: bool
    format: str = ""
    condition: str = ""
    label: str = ""
    year: int | None = None


class BaseParser(ABC):
    store_slug: str
    country: str
    base_url: str

    @abstractmethod
    def parse_product(self, html: str, url: str) -> ParsedOffer:
        raise NotImplementedError

    def parse_sitemap_locations(self, xml: str) -> list[str]:
        root = ElementTree.fromstring(xml)
        namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        return [
            element.text.strip()
            for element in root.findall(".//sm:loc", namespace)
            if element.text and element.text.strip()
        ]

    def is_sitemap_index(self, xml: str) -> bool:
        root = ElementTree.fromstring(xml)
        return root.tag.endswith("sitemapindex")

    def parse_sitemap(self, xml: str) -> list[str]:
        return self.parse_sitemap_locations(xml)
