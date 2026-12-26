from decimal import Decimal
from pathlib import Path

from django.test import SimpleTestCase
from parsers.registry import available_parsers, get_parser
from parsers.ru.plastinki import PlastinkiParser
from parsers.ru.recordsale import RecordsaleParser
from parsers.ru.rpm45 import Rpm45Parser

FIXTURES = Path(__file__).parent / "fixtures"


class RecordsaleParserTests(SimpleTestCase):
    parser = RecordsaleParser()

    def load(self, name: str) -> str:
        return (FIXTURES / name).read_text(encoding="utf-8")

    def test_parse_vinyl_offer(self):
        url = (
            "https://recordsale.ru/product/25625662-Schleswig-Symphony-Orchestra"
            "-conducted-by-Paul-Waldski-Classical-Masterpieces"
        )

        offer = self.parser.parse_product(self.load("recordsale_vinyl.html"), url)

        self.assertEqual(offer.external_id, "25625662")
        self.assertEqual(offer.artist, "Schleswig Symphony Orchestra ,conducted by Paul Waldski")
        self.assertEqual(offer.title, "Classical Masterpieces")
        self.assertEqual(offer.price, Decimal("3190.00"))
        self.assertEqual(offer.currency, "RUB")
        self.assertTrue(offer.in_stock)
        self.assertEqual(offer.format, "1×Vinyl")
        self.assertEqual(offer.condition, "Very Good Plus (VG+)")
        self.assertEqual(offer.label, "Bravo! Records")
        self.assertEqual(offer.year, 1964)
        self.assertEqual(offer.url, url)

    def test_parse_cassette_offer(self):
        url = "https://recordsale.ru/product/13830950-Cathy-Dennis-Into-The-Skyline"

        offer = self.parser.parse_product(self.load("recordsale_cassette.html"), url)

        self.assertEqual(offer.artist, "Cathy Dennis")
        self.assertEqual(offer.title, "Into The Skyline")
        self.assertEqual(offer.format, "1×Cassette")
        self.assertEqual(offer.label, "Polydor")
        self.assertEqual(offer.year, 1992)

    def test_sitemap_keeps_only_product_urls(self):
        urls = self.parser.parse_sitemap(self.load("recordsale_sitemap.xml"))

        self.assertEqual(
            urls,
            [
                "https://recordsale.ru/product/25625662-Schleswig-Symphony-Orchestra",
                "https://recordsale.ru/product/13830950-Cathy-Dennis-Into-The-Skyline",
            ],
        )

    def test_missing_product_jsonld_raises(self):
        with self.assertRaises(ValueError):
            self.parser.parse_product("<html></html>", "https://recordsale.ru/product/1")


class PlastinkiParserTests(SimpleTestCase):
    parser = PlastinkiParser()

    def load(self, name: str) -> str:
        return (FIXTURES / name).read_text(encoding="utf-8")

    def test_parse_vinyl_offer(self):
        url = "https://plastinki.ru/catalog/vinil/10-cc-0805520240147/"

        offer = self.parser.parse_product(self.load("plastinki_vinyl.html"), url)

        self.assertEqual(offer.external_id, "0805520240147")
        self.assertEqual(offer.artist, "10 CC")
        self.assertEqual(offer.title, "The Original Soundtrack")
        self.assertEqual(offer.price, Decimal("5129.00"))
        self.assertEqual(offer.currency, "RUB")
        self.assertTrue(offer.in_stock)
        self.assertEqual(offer.format, "LP")
        self.assertEqual(offer.label, "Mercury")
        self.assertEqual(offer.year, 2023)
        self.assertEqual(offer.condition, "")
        self.assertEqual(offer.url, url)

    def test_out_of_stock_product(self):
        html = self.load("plastinki_vinyl.html").replace("InStock", "OutOfStock")

        offer = self.parser.parse_product(
            html,
            "https://plastinki.ru/catalog/vinil/10-cc-0805520240147/",
        )

        self.assertFalse(offer.in_stock)

    def test_sitemap_keeps_only_vinyl(self):
        urls = self.parser.parse_sitemap(self.load("plastinki_sitemap.xml"))

        self.assertEqual(urls, ["https://plastinki.ru/catalog/vinil/10-cc-0805520240147/"])

    def test_sitemap_index(self):
        xml = self.load("plastinki_sitemap_index.xml")

        self.assertTrue(self.parser.is_sitemap_index(xml))
        self.assertEqual(
            self.parser.parse_sitemap_locations(xml),
            ["https://plastinki.ru/sitemap-1.xml"],
        )


class RegistryTests(SimpleTestCase):
    def test_recordsale_parser(self):
        parser = get_parser("RU", "recordsale")

        self.assertIsInstance(parser, RecordsaleParser)
        self.assertEqual(parser.country, "RU")

    def test_45rpm_uses_same_parser(self):
        parser = get_parser("ru", "45rpm")

        self.assertIsInstance(parser, Rpm45Parser)
        self.assertEqual(parser.store_slug, "45rpm")

    def test_plastinki_parser(self):
        parser = get_parser("RU", "plastinki")

        self.assertIsInstance(parser, PlastinkiParser)
        self.assertEqual(parser.store_slug, "plastinki")

    def test_unknown_parser_raises(self):
        with self.assertRaises(LookupError):
            get_parser("RU", "unknown")

    def test_available_parsers(self):
        self.assertEqual(
            set(available_parsers()),
            {("RU", "recordsale"), ("RU", "45rpm"), ("RU", "plastinki")},
        )
