from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase, override_settings

from shop.models import Offer, PriceHistory, Store
from shop.tasks import update_all_stores, update_store

FIXTURES = Path(__file__).parent / "fixtures"


class FakeResponse:
    def __init__(self, text: str):
        self.text = text

    def raise_for_status(self):
        pass


class FakeClient:
    def __init__(self, sitemap: str, product: str):
        self.sitemap = sitemap
        self.product = product

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url: str) -> FakeResponse:
        if url.endswith("/sitemap.xml"):
            return FakeResponse(self.sitemap)
        return FakeResponse(self.product)


class UrlFakeClient:
    def __init__(self, pages: dict[str, str]):
        self.pages = pages

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url: str) -> FakeResponse:
        return FakeResponse(self.pages[url])


def fake_client(sitemap: str, product: str):
    return lambda: FakeClient(sitemap, product)


@override_settings(PARSER_REQUEST_DELAY=0, PARSER_MAX_PRODUCTS=0)
class UpdateStoreTaskTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(
            name="Recordsale",
            slug="recordsale",
            country="RU",
            base_url="https://recordsale.ru",
        )
        self.sitemap = (FIXTURES / "recordsale_sitemap_one.xml").read_text(encoding="utf-8")
        self.product = (FIXTURES / "recordsale_vinyl.html").read_text(encoding="utf-8")

    def test_updates_offer_from_store(self):
        with patch("shop.tasks._http_client", fake_client(self.sitemap, self.product)):
            stats = update_store.run("recordsale")

        self.assertEqual(stats["saved"], 1)
        self.assertEqual(stats["errors"], 0)
        self.assertEqual(Offer.objects.count(), 1)
        self.assertEqual(PriceHistory.objects.count(), 1)

    def test_non_vinyl_products_are_skipped(self):
        cassette = (FIXTURES / "recordsale_cassette.html").read_text(encoding="utf-8")

        with patch("shop.tasks._http_client", fake_client(self.sitemap, cassette)):
            stats = update_store.run("recordsale")

        self.assertEqual(stats["skipped"], 1)
        self.assertEqual(Offer.objects.count(), 0)

    @override_settings(PARSER_MAX_PRODUCTS=1)
    def test_cursor_rotates_over_sitemap(self):
        sitemap = (FIXTURES / "recordsale_sitemap.xml").read_text(encoding="utf-8")

        with patch("shop.tasks._http_client", fake_client(sitemap, self.product)):
            update_store.run("recordsale")
        self.store.refresh_from_db()
        self.assertEqual(self.store.sync_cursor, 1)

        with patch("shop.tasks._http_client", fake_client(sitemap, self.product)):
            update_store.run("recordsale")
        self.store.refresh_from_db()
        self.assertEqual(self.store.sync_cursor, 0)

    def test_plastinki_sitemap_index(self):
        store = Store.objects.create(
            name="Plastinki",
            slug="plastinki",
            country="RU",
            base_url="https://plastinki.ru",
        )
        product_url = "https://plastinki.ru/catalog/vinil/10-cc-0805520240147/"
        pages = {
            "https://plastinki.ru/sitemap.xml": (
                FIXTURES / "plastinki_sitemap_index.xml"
            ).read_text(encoding="utf-8"),
            "https://plastinki.ru/sitemap-1.xml": (
                FIXTURES / "plastinki_sitemap.xml"
            ).read_text(encoding="utf-8"),
            product_url: (FIXTURES / "plastinki_vinyl.html").read_text(encoding="utf-8"),
        }

        with patch("shop.tasks._http_client", lambda: UrlFakeClient(pages)):
            stats = update_store.run("plastinki")

        self.assertEqual(stats["saved"], 1)
        offer = Offer.objects.get(store=store)
        self.assertEqual(offer.release.title, "The Original Soundtrack")
        self.assertEqual(offer.price, Decimal("5129.0"))

    def test_unknown_store_is_skipped(self):
        stats = update_store.run("unknown")

        self.assertEqual(stats, {"store": "unknown", "status": "skipped"})

    def test_inactive_store_is_skipped(self):
        Store.objects.filter(slug="recordsale").update(is_active=False)

        stats = update_store.run("recordsale")

        self.assertEqual(stats["status"], "skipped")


class UpdateAllStoresTaskTests(TestCase):
    def test_queues_only_active_stores(self):
        Store.objects.create(
            name="Active",
            slug="active",
            country="RU",
            base_url="https://active.example",
        )
        Store.objects.create(
            name="Disabled",
            slug="disabled",
            country="RU",
            base_url="https://disabled.example",
            is_active=False,
        )

        with patch("shop.tasks.update_store.delay") as delay:
            result = update_all_stores.run()

        self.assertEqual(result, {"queued": 1})
        delay.assert_called_once_with("active")
