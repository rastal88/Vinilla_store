import logging
import time
from urllib.parse import urljoin

import httpx
from celery import shared_task
from django.conf import settings
from django.db.models import F
from parsers.registry import get_parser

from .discogs import mark_checked, match_discogs_id, merge_release
from .models import Release, Store
from .updating import deactivate_missing_offers, update_offer

logger = logging.getLogger(__name__)

USER_AGENT = "VinylSearchBot/0.1"
DISCOGS_SEARCH_URL = "https://api.discogs.com/database/search"


def _http_client() -> httpx.Client:
    return httpx.Client(timeout=20, follow_redirects=True, headers={"User-Agent": USER_AGENT})


def _fetch_sitemap_urls(client, parser, sitemap_url: str) -> list[str]:
    response = client.get(sitemap_url)
    response.raise_for_status()

    if not parser.is_sitemap_index(response.text):
        return parser.parse_sitemap(response.text)

    urls = []
    for location in parser.parse_sitemap_locations(response.text):
        child = client.get(location)
        child.raise_for_status()
        urls.extend(parser.parse_sitemap(child.text))
    return urls


@shared_task(
    autoretry_for=(httpx.HTTPError,),
    retry_backoff=60,
    retry_kwargs={"max_retries": 3},
)
def update_store(store_slug: str) -> dict:
    store = Store.objects.filter(slug=store_slug, is_active=True).first()
    if store is None:
        logger.warning("store %s not found or inactive", store_slug)
        return {"store": store_slug, "status": "skipped"}

    parser = get_parser(store.country, store.slug)
    stats = {
        "store": store.slug,
        "products": 0,
        "saved": 0,
        "skipped": 0,
        "errors": 0,
        "deactivated": 0,
    }

    with _http_client() as client:
        all_urls = _fetch_sitemap_urls(client, parser, urljoin(store.base_url, "/sitemap.xml"))
        stats["products"] = len(all_urls)

        limit = settings.PARSER_MAX_PRODUCTS
        if limit and limit < len(all_urls):
            start = store.sync_cursor % len(all_urls)
            urls = all_urls[start : start + limit]
            next_cursor = (start + limit) % len(all_urls)
        else:
            urls = all_urls
            next_cursor = 0

        for url in urls:
            try:
                response = client.get(url)
                response.raise_for_status()
                parsed = parser.parse_product(response.text, url)
            except Exception:
                logger.exception("failed to parse %s", url)
                stats["errors"] += 1
                continue
            finally:
                if settings.PARSER_REQUEST_DELAY:
                    time.sleep(settings.PARSER_REQUEST_DELAY)

            offer = update_offer(store, parsed)
            if offer is None:
                stats["skipped"] += 1
            else:
                stats["saved"] += 1

        stats["deactivated"] = deactivate_missing_offers(store, set(all_urls))
        store.sync_cursor = next_cursor
        store.save(update_fields=["sync_cursor"])

    return stats


@shared_task
def update_all_stores() -> dict:
    slugs = list(Store.objects.filter(is_active=True).values_list("slug", flat=True))
    for slug in slugs:
        update_store.delay(slug)
    return {"queued": len(slugs)}


def _discogs_client() -> httpx.Client:
    return httpx.Client(
        timeout=20,
        follow_redirects=True,
        headers={
            "User-Agent": USER_AGENT,
            "Authorization": f"Discogs token={settings.DISCOGS_TOKEN}",
        },
    )


@shared_task
def merge_releases() -> dict:
    if not settings.DISCOGS_TOKEN:
        logger.warning("DISCOGS_TOKEN is not set")
        return {"status": "skipped"}

    limit = settings.DISCOGS_MAX_RELEASES
    releases = list(
        Release.objects.filter(discogs_id__isnull=True)
        .select_related("artist")
        .order_by(F("discogs_checked_at").asc(nulls_first=True), "id")[:limit]
    )
    stats = {"checked": 0, "matched": 0, "merged": 0, "errors": 0}
    if not releases:
        return stats

    with _discogs_client() as client:
        for release in releases:
            original_pk = release.pk
            try:
                response = client.get(
                    DISCOGS_SEARCH_URL,
                    params={
                        "artist": release.artist.name,
                        "release_title": release.title,
                        "type": "release",
                        "per_page": 10,
                    },
                )
                response.raise_for_status()
                results = response.json().get("results", [])
            except Exception:
                logger.exception("Discogs search failed for release %s", release.pk)
                stats["errors"] += 1
                continue
            finally:
                if settings.DISCOGS_REQUEST_DELAY:
                    time.sleep(settings.DISCOGS_REQUEST_DELAY)

            stats["checked"] += 1
            discogs_id = match_discogs_id(
                release.artist.name,
                release.title,
                results,
                release.year,
            )
            if discogs_id is None:
                mark_checked(release)
                continue

            stats["matched"] += 1
            target = merge_release(release, discogs_id)
            if target.pk != original_pk:
                stats["merged"] += 1

    return stats
