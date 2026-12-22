from decimal import Decimal
from unittest import skipUnless

from django.db import connection
from django.test import TestCase
from django.urls import reverse

from shop.models import Artist, Offer, Release, Store
from shop.search import search_releases


class SearchDataMixin:
    @classmethod
    def setUpTestData(cls):
        cls.nirvana = Artist.objects.create(name="Nirvana", slug="nirvana")
        cls.queen = Artist.objects.create(name="Queen", slug="queen")
        cls.metallica = Artist.objects.create(name="Metallica", slug="metallica")

        cls.nevermind = Release.objects.create(artist=cls.nirvana, title="Nevermind", year=1991)
        cls.greatest = Release.objects.create(artist=cls.queen, title="Greatest Hits", year=1981)
        cls.ride = Release.objects.create(
            artist=cls.metallica,
            title="Ride the Lightning",
            year=1984,
        )

        cls.recordsale = Store.objects.create(
            name="Recordsale",
            slug="recordsale",
            country="RU",
            base_url="https://recordsale.ru",
        )
        cls.rpm45 = Store.objects.create(
            name="45Rpm",
            slug="45rpm",
            country="RU",
            base_url="https://45rpm.ru",
        )
        cls.foreign = Store.objects.create(
            name="US Store",
            slug="us-store",
            country="US",
            base_url="https://example.com",
        )

        Offer.objects.create(
            release=cls.nevermind,
            store=cls.recordsale,
            url="https://recordsale.ru/product/1",
            price=Decimal("4500.00"),
        )
        Offer.objects.create(
            release=cls.nevermind,
            store=cls.rpm45,
            url="https://45rpm.ru/product/1",
            price=Decimal("4200.00"),
        )
        Offer.objects.create(
            release=cls.nevermind,
            store=cls.recordsale,
            url="https://recordsale.ru/product/2",
            price=Decimal("1000.00"),
            in_stock=False,
        )
        Offer.objects.create(
            release=cls.greatest,
            store=cls.recordsale,
            url="https://recordsale.ru/product/3",
            price=Decimal("3000.00"),
        )
        Offer.objects.create(
            release=cls.ride,
            store=cls.rpm45,
            url="https://45rpm.ru/product/4",
            price=Decimal("5000.00"),
        )
        Offer.objects.create(
            release=cls.greatest,
            store=cls.foreign,
            url="https://us.example/product/5",
            price=Decimal("10.00"),
            currency="USD",
        )


class SearchReleasesTests(SearchDataMixin, TestCase):
    def titles(self, **kwargs):
        return list(search_releases(**kwargs).values_list("title", flat=True))

    def test_empty_query_returns_all_releases(self):
        self.assertEqual(
            self.titles(),
            ["Ride the Lightning", "Nevermind", "Greatest Hits"],
        )

    def test_search_by_artist(self):
        self.assertEqual(self.titles(query="nirvana"), ["Nevermind"])

    def test_search_by_title(self):
        self.assertEqual(self.titles(query="greatest hits"), ["Greatest Hits"])

    def test_only_active_offers_in_country_count(self):
        release = search_releases(query="queen").get()

        self.assertEqual(release.min_price, Decimal("3000.00"))
        self.assertEqual(len(release.active_offers), 1)
        self.assertEqual(release.active_offers[0].currency, "RUB")

    def test_inactive_offers_are_ignored(self):
        release = search_releases(query="nirvana").get()

        self.assertEqual(release.min_price, Decimal("4200.00"))
        self.assertEqual(
            [offer.price for offer in release.active_offers],
            [Decimal("4200.00"), Decimal("4500.00")],
        )

    def test_min_price_filter(self):
        self.assertEqual(
            self.titles(min_price=Decimal("3100")),
            ["Ride the Lightning", "Nevermind"],
        )

    def test_max_price_filter(self):
        self.assertEqual(
            self.titles(max_price=Decimal("4200")),
            ["Nevermind", "Greatest Hits"],
        )

    def test_sort_by_price_asc(self):
        self.assertEqual(
            self.titles(sort="price_asc"),
            ["Greatest Hits", "Nevermind", "Ride the Lightning"],
        )

    def test_sort_by_price_desc(self):
        self.assertEqual(
            self.titles(sort="price_desc"),
            ["Ride the Lightning", "Nevermind", "Greatest Hits"],
        )


@skipUnless(connection.vendor == "postgresql", "pg_trgm requires PostgreSQL")
class TrigramSearchTests(SearchDataMixin, TestCase):
    def titles(self, query):
        return list(search_releases(query=query).values_list("title", flat=True))

    def test_typo_in_artist(self):
        self.assertIn("Nevermind", self.titles("nirvna"))

    def test_typo_in_title(self):
        self.assertIn("Nevermind", self.titles("nevermnd"))


class SearchViewTests(SearchDataMixin, TestCase):
    def test_search_page_renders(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Поиск пластинок")
        self.assertContains(response, "Nevermind")

    def test_query_filters_results(self):
        response = self.client.get(reverse("home"), {"q": "queen"})

        self.assertContains(response, "Greatest Hits")
        self.assertNotContains(response, "Nevermind")

    def test_invalid_price_shows_error(self):
        response = self.client.get(reverse("home"), {"min_price": "abc"})

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context["form"].errors)

    def test_min_greater_than_max_shows_error(self):
        response = self.client.get(
            reverse("home"),
            {"min_price": "5000", "max_price": "1000"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.context["form"].is_valid())


class PaginationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        store = Store.objects.create(
            name="Recordsale",
            slug="recordsale",
            country="RU",
            base_url="https://recordsale.ru",
        )
        artist = Artist.objects.create(name="Various", slug="various")
        for index in range(25):
            release = Release.objects.create(
                artist=artist,
                title=f"Album {index:02d}",
                year=2000,
            )
            Offer.objects.create(
                release=release,
                store=store,
                url=f"https://recordsale.ru/product/{index}",
                price=Decimal("1000.00"),
            )

    def test_first_page_has_20_releases(self):
        response = self.client.get(reverse("home"))

        self.assertEqual(len(response.context["page_obj"].object_list), 20)

    def test_second_page_has_5_releases(self):
        response = self.client.get(reverse("home"), {"page": 2})

        self.assertEqual(len(response.context["page_obj"].object_list), 5)
