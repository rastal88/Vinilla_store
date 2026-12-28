from decimal import Decimal

from django.test import TestCase
from parsers.base import ParsedOffer

from shop.models import Offer, PriceHistory, Release, Store
from shop.updating import deactivate_missing_offers, is_vinyl, update_offer


class IsVinylTests(TestCase):
    def test_vinyl_formats(self):
        self.assertTrue(is_vinyl("1×Vinyl"))
        self.assertTrue(is_vinyl("2×LP"))
        self.assertTrue(is_vinyl("Винил"))

    def test_other_formats(self):
        self.assertFalse(is_vinyl("1×Cassette"))
        self.assertFalse(is_vinyl("1×CD"))

    def test_unknown_format_is_kept(self):
        self.assertTrue(is_vinyl(""))


class UpdateOfferTests(TestCase):
    def setUp(self):
        self.store = Store.objects.create(
            name="Recordsale",
            slug="recordsale",
            country="RU",
            base_url="https://recordsale.ru",
        )

    def parsed(self, **overrides) -> ParsedOffer:
        data = {
            "external_id": "25625662",
            "artist": "Schleswig Symphony Orchestra ,conducted by Paul Waldski",
            "title": "Classical Masterpieces",
            "url": "https://recordsale.ru/product/25625662-classical-masterpieces",
            "price": Decimal("3190.00"),
            "currency": "RUB",
            "in_stock": True,
            "format": "1×Vinyl",
            "condition": "Very Good Plus (VG+)",
            "label": "Bravo! Records",
            "year": 1964,
        }
        data.update(overrides)
        return ParsedOffer(**data)

    def test_creates_offer_and_price_history(self):
        offer = update_offer(self.store, self.parsed())

        self.assertIsNotNone(offer)
        self.assertEqual(offer.release.artist.name, self.parsed().artist)
        self.assertEqual(offer.release.title, "Classical Masterpieces")
        self.assertEqual(offer.release.year, 1964)
        self.assertEqual(offer.release.label, "Bravo! Records")
        self.assertEqual(offer.condition, "Very Good Plus (VG+)")
        self.assertEqual(PriceHistory.objects.get().price, Decimal("3190.00"))

    def test_repeated_update_does_not_duplicate(self):
        update_offer(self.store, self.parsed())
        update_offer(self.store, self.parsed())

        self.assertEqual(Offer.objects.count(), 1)
        self.assertEqual(PriceHistory.objects.count(), 1)

    def test_price_change_adds_history(self):
        update_offer(self.store, self.parsed())
        offer = update_offer(self.store, self.parsed(price=Decimal("2990.00")))

        self.assertEqual(offer.price, Decimal("2990.00"))
        self.assertEqual(PriceHistory.objects.count(), 2)
        self.assertEqual(offer.price_history.first().price, Decimal("2990.00"))

    def test_non_vinyl_is_skipped(self):
        offer = update_offer(self.store, self.parsed(format="1×Cassette"))

        self.assertIsNone(offer)
        self.assertEqual(Offer.objects.count(), 0)

    def test_external_id_dedupes_when_url_changes(self):
        update_offer(self.store, self.parsed())
        offer = update_offer(
            self.store,
            self.parsed(url="https://recordsale.ru/product/25625662-classical-masterpieces-2"),
        )

        self.assertEqual(Offer.objects.count(), 1)
        self.assertEqual(offer.url, "https://recordsale.ru/product/25625662-classical-masterpieces-2")
        self.assertEqual(PriceHistory.objects.count(), 1)

    def test_keeps_merged_release_on_update(self):
        offer = update_offer(self.store, self.parsed())
        release = offer.release
        release.discogs_id = 13814
        release.save(update_fields=["discogs_id"])

        updated = update_offer(
            self.store,
            self.parsed(title="Classical Masterpieces (Reissue)"),
        )

        self.assertEqual(updated.release_id, release.pk)
        self.assertEqual(Release.objects.count(), 1)

    def test_deactivate_missing_offers(self):
        first = update_offer(self.store, self.parsed())
        second = update_offer(
            self.store,
            self.parsed(external_id="222", url="https://recordsale.ru/product/2"),
        )

        updated = deactivate_missing_offers(self.store, {first.url})

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual(updated, 1)
        self.assertTrue(first.in_stock)
        self.assertFalse(second.in_stock)

    def test_deactivate_with_empty_sitemap_is_noop(self):
        update_offer(self.store, self.parsed())

        self.assertEqual(deactivate_missing_offers(self.store, set()), 0)
