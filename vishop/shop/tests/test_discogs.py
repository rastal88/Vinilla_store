from decimal import Decimal
from unittest.mock import patch

from django.test import TestCase, override_settings

from shop.discogs import mark_checked, match_discogs_id, merge_release
from shop.models import Artist, Offer, Release, Store
from shop.tasks import merge_releases


class MatchDiscogsIdTests(TestCase):
    results = [
        {
            "id": 8546864,
            "master_id": 13814,
            "title": "Nirvana - Nevermind",
            "year": "1991",
            "type": "release",
        },
        {
            "id": 7107634,
            "master_id": 13814,
            "title": "Nirvana - Nevermind",
            "year": "2015",
            "type": "release",
        },
        {
            "id": 999,
            "master_id": 0,
            "title": "Nirvana - Bleach",
            "year": "1989",
            "type": "release",
        },
    ]

    def test_prefers_master_id(self):
        result = match_discogs_id("Nirvana", "Nevermind", self.results, 1991)

        self.assertEqual(result, 13814)

    def test_uses_release_id_without_master(self):
        results = [
            {
                "id": 999,
                "master_id": 0,
                "title": "Nirvana - Bleach",
                "year": "1989",
                "type": "release",
            }
        ]

        self.assertEqual(match_discogs_id("Nirvana", "Bleach", results), 999)

    def test_rejects_wrong_artist_or_title(self):
        self.assertIsNone(match_discogs_id("Queen", "Nevermind", self.results))
        self.assertIsNone(match_discogs_id("Nirvana", "In Utero", self.results))

    def test_normalizes_punctuation_and_case(self):
        results = [{"id": 1, "master_id": 2, "title": "AC/DC - Back In Black", "type": "release"}]

        self.assertEqual(match_discogs_id("ac dc", "back in black", results), 2)


class MergeReleaseTests(TestCase):
    def setUp(self):
        self.artist = Artist.objects.create(name="Nirvana", slug="nirvana")
        self.other_artist = Artist.objects.create(name="Nirvana US", slug="nirvana-us")
        self.store = Store.objects.create(
            name="Recordsale",
            slug="recordsale",
            country="RU",
            base_url="https://recordsale.ru",
        )

    def test_sets_discogs_id(self):
        release = Release.objects.create(artist=self.artist, title="Nevermind", year=1991)

        result = merge_release(release, 13814)

        release.refresh_from_db()
        self.assertEqual(result.pk, release.pk)
        self.assertEqual(release.discogs_id, 13814)
        self.assertIsNotNone(release.discogs_checked_at)

    def test_merges_duplicate_and_moves_offers(self):
        target = Release.objects.create(
            artist=self.artist,
            title="Nevermind",
            year=None,
            discogs_id=13814,
        )
        duplicate = Release.objects.create(
            artist=self.other_artist,
            title="Nevermind",
            year=1991,
            label="DGC",
        )
        offer = Offer.objects.create(
            release=duplicate,
            store=self.store,
            url="https://recordsale.ru/product/1",
            price=Decimal("3000.00"),
        )

        result = merge_release(duplicate, 13814)

        offer.refresh_from_db()
        target.refresh_from_db()
        self.assertEqual(result.pk, target.pk)
        self.assertEqual(offer.release_id, target.pk)
        self.assertFalse(Release.objects.filter(pk=duplicate.pk).exists())
        self.assertEqual(target.year, 1991)
        self.assertEqual(target.label, "DGC")

    def test_mark_checked_sets_timestamp(self):
        release = Release.objects.create(artist=self.artist, title="Nevermind", year=1991)

        mark_checked(release)

        release.refresh_from_db()
        self.assertIsNotNone(release.discogs_checked_at)


class FakeDiscogsResponse:
    def __init__(self, results: list[dict]):
        self._results = results

    def raise_for_status(self):
        pass

    def json(self):
        return {"results": self._results}


class FakeDiscogsClient:
    def __init__(self, results_by_title: dict[str, list[dict]]):
        self.results_by_title = results_by_title
        self.calls = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def get(self, url: str, params: dict | None = None) -> FakeDiscogsResponse:
        self.calls.append((url, params))
        results = self.results_by_title.get(params["release_title"], [])
        return FakeDiscogsResponse(results)


@override_settings(
    DISCOGS_TOKEN="test-token",
    DISCOGS_REQUEST_DELAY=0,
    DISCOGS_MAX_RELEASES=50,
)
class MergeReleasesTaskTests(TestCase):
    def setUp(self):
        self.artist = Artist.objects.create(name="Nirvana", slug="nirvana")
        self.store = Store.objects.create(
            name="Recordsale",
            slug="recordsale",
            country="RU",
            base_url="https://recordsale.ru",
        )
        self.release = Release.objects.create(artist=self.artist, title="Nevermind", year=1991)
        Offer.objects.create(
            release=self.release,
            store=self.store,
            url="https://recordsale.ru/product/1",
            price=Decimal("3000.00"),
        )

    def test_enriches_release(self):
        results = {
            "Nevermind": [
                {
                    "id": 8546864,
                    "master_id": 13814,
                    "title": "Nirvana - Nevermind",
                    "year": "1991",
                    "type": "release",
                }
            ]
        }
        client = FakeDiscogsClient(results)

        with patch("shop.tasks._discogs_client", lambda: client):
            stats = merge_releases.run()

        self.release.refresh_from_db()
        self.assertEqual(stats["checked"], 1)
        self.assertEqual(stats["matched"], 1)
        self.assertEqual(stats["merged"], 0)
        self.assertEqual(self.release.discogs_id, 13814)
        self.assertEqual(client.calls[0][1]["artist"], "Nirvana")

    def test_no_match_marks_checked(self):
        with patch("shop.tasks._discogs_client", lambda: FakeDiscogsClient({})):
            stats = merge_releases.run()

        self.release.refresh_from_db()
        self.assertEqual(stats["checked"], 1)
        self.assertEqual(stats["matched"], 0)
        self.assertIsNone(self.release.discogs_id)
        self.assertIsNotNone(self.release.discogs_checked_at)

    def test_merges_duplicate_release(self):
        duplicate_artist = Artist.objects.create(name="nirvana", slug="nirvana-2")
        duplicate = Release.objects.create(
            artist=duplicate_artist,
            title="Nevermind",
            year=1991,
        )
        Offer.objects.create(
            release=duplicate,
            store=self.store,
            url="https://recordsale.ru/product/2",
            price=Decimal("3100.00"),
        )
        results = {
            "Nevermind": [
                {
                    "id": 8546864,
                    "master_id": 13814,
                    "title": "Nirvana - Nevermind",
                    "year": "1991",
                    "type": "release",
                }
            ]
        }

        with patch("shop.tasks._discogs_client", lambda: FakeDiscogsClient(results)):
            stats = merge_releases.run()

        self.assertFalse(Release.objects.filter(pk=duplicate.pk).exists())
        self.assertEqual(Offer.objects.filter(release=self.release).count(), 2)
        self.assertEqual(stats["checked"], 2)
        self.assertEqual(stats["matched"], 2)
        self.assertEqual(stats["merged"], 1)

    @override_settings(DISCOGS_TOKEN="")
    def test_without_token_skips(self):
        stats = merge_releases.run()

        self.assertEqual(stats, {"status": "skipped"})
