from django.db import IntegrityError, transaction
from django.test import TestCase

from shop.models import Artist, Offer, PriceHistory, Release, Store


class CatalogModelsTests(TestCase):
    def setUp(self):
        self.artist = Artist.objects.create(name="Nirvana", slug="nirvana")
        self.release = Release.objects.create(
            artist=self.artist,
            title="Nevermind",
            year=1991,
            label="DGC",
            format="LP",
        )
        self.store = Store.objects.create(
            name="Vinyl RU",
            slug="vinylru",
            country="RU",
            base_url="https://example.com",
        )
        self.offer = Offer.objects.create(
            release=self.release,
            store=self.store,
            url="https://example.com/nirvana-nevermind",
            price="4500.00",
        )

    def test_release_str(self):
        self.assertEqual(str(self.release), "Nirvana — Nevermind")

    def test_offer_defaults(self):
        self.assertEqual(self.offer.currency, "RUB")
        self.assertTrue(self.offer.in_stock)
        self.assertIsNotNone(self.offer.last_seen_at)

    def test_duplicate_release_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Release.objects.create(artist=self.artist, title="Nevermind", year=1991)

    def test_same_title_with_other_year_allowed(self):
        Release.objects.create(artist=self.artist, title="Nevermind", year=2001)

        self.assertEqual(self.artist.releases.count(), 2)

    def test_duplicate_offer_url_rejected(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Offer.objects.create(
                release=self.release,
                store=self.store,
                url=self.offer.url,
                price="4300.00",
            )

    def test_price_history_is_ordered_newest_first(self):
        PriceHistory.objects.create(offer=self.offer, price="4500.00")
        PriceHistory.objects.create(offer=self.offer, price="4300.00")

        prices = list(self.offer.price_history.values_list("price", flat=True))

        self.assertEqual([str(price) for price in prices], ["4300.00", "4500.00"])

    def test_deleting_offer_deletes_price_history(self):
        PriceHistory.objects.create(offer=self.offer, price="4500.00")

        self.offer.delete()

        self.assertEqual(PriceHistory.objects.count(), 0)
