import re
import unicodedata
from difflib import SequenceMatcher

from django.db import transaction
from django.utils import timezone

from .models import Offer, Release

MIN_ARTIST_SCORE = 0.7
MIN_ALBUM_SCORE = 0.75
YEAR_BONUS = 0.05


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text or "").lower()
    return re.sub(r"[^a-z0-9а-яё]+", " ", text).strip()


def match_discogs_id(
    artist_name: str,
    title: str,
    results: list[dict],
    year: int | None = None,
) -> int | None:
    target_artist = normalize(artist_name)
    target_title = normalize(title)
    best_id = None
    best_score = 0.0

    for result in results:
        if result.get("type", "release") != "release":
            continue

        result_title = result.get("title") or ""
        if " - " not in result_title:
            continue

        result_artist, result_album = result_title.split(" - ", 1)
        artist_score = _ratio(target_artist, normalize(result_artist))
        album_score = _ratio(target_title, normalize(result_album))

        if artist_score < MIN_ARTIST_SCORE or album_score < MIN_ALBUM_SCORE:
            continue

        score = (artist_score + album_score) / 2
        if year and str(result.get("year")) == str(year):
            score += YEAR_BONUS

        discogs_id = result.get("master_id") or result.get("id")
        if discogs_id and score > best_score:
            best_score = score
            best_id = int(discogs_id)

    return best_id


def mark_checked(release: Release) -> None:
    release.discogs_checked_at = timezone.now()
    release.save(update_fields=["discogs_checked_at", "updated"])


@transaction.atomic
def merge_release(release: Release, discogs_id: int) -> Release:
    target = Release.objects.filter(discogs_id=discogs_id).exclude(pk=release.pk).first()
    now = timezone.now()

    if target is None:
        release.discogs_id = discogs_id
        release.discogs_checked_at = now
        release.save(update_fields=["discogs_id", "discogs_checked_at", "updated"])
        return release

    metadata = {
        "year": target.year or release.year,
        "label": target.label or release.label,
        "format": target.format or release.format,
    }
    Offer.objects.filter(release=release).update(release=target)
    release.delete()

    changed = False
    for field, value in metadata.items():
        if getattr(target, field) != value:
            setattr(target, field, value)
            changed = True
    if not target.discogs_checked_at:
        target.discogs_checked_at = now
        changed = True
    if changed:
        target.save(update_fields=[*metadata.keys(), "discogs_checked_at", "updated"])

    return target


def _ratio(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()
